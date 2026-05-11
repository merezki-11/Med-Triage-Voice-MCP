"""
Med-Triage Voice — MCP Server
==============================
Wraps the clinical intake pipeline as a Model Context Protocol (MCP) server.
Exposes 4 tools that any MCP-compatible AI client can call:

  1. transcribe_audio        — Audio file → raw transcript text
  2. extract_clinical_data   — Transcript text → structured clinical JSON
  3. build_fhir_bundle       — Clinical JSON → FHIR R4 Bundle
  4. full_intake_pipeline    — Audio file → FHIR R4 Bundle (all 3 steps chained)

Run with:
    python -m mcp_server.server

Or configure in mcp_config.json for Claude Desktop.
"""

import sys
import os
import json

# ---------------------------------------------------------------------------
# Path fix: allow imports from the project root (app.services.*)
# ---------------------------------------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mcp.server.fastmcp import FastMCP
from app.services.transcription import transcribe_audio as _transcribe
from app.services.analysis import analyze_clinical_text as _analyze
from mcp_server.fhir.bundle import build_fhir_bundle as _build_bundle

# ---------------------------------------------------------------------------
# MCP Server Initialization
# ---------------------------------------------------------------------------
mcp = FastMCP(
    name="Med-Triage Voice MCP",
    instructions=(
        "You are a clinical intake assistant powered by the Med-Triage Voice system. "
        "Use the available tools to transcribe patient audio, extract structured clinical "
        "data, and produce FHIR R4-compliant records ready for electronic health systems."
    ),
)


# ===========================================================================
# TOOL 1: transcribe_audio
# ===========================================================================
@mcp.tool()
def transcribe_audio(file_path: str) -> str:
    """
    Transcribe a patient audio recording into text using the Whisper model.

    Args:
        file_path: Absolute or relative path to the audio file (.wav, .mp3, .m4a).

    Returns:
        A JSON string containing:
          - text (str): The raw transcribed text.
          - language (str): Detected language code (e.g. "en").
          - language_probability (float): Confidence score for the detected language.
    """
    if not os.path.exists(file_path):
        return json.dumps({"error": f"Audio file not found: {file_path}"})

    result = _transcribe(file_path)
    return json.dumps(result, indent=2)


# ===========================================================================
# TOOL 2: extract_clinical_data
# ===========================================================================
@mcp.tool()
def extract_clinical_data(transcript: str) -> str:
    """
    Extract structured clinical data from a patient transcript using Gemini AI.

    The model corrects speech-to-text errors, classifies symptom severity,
    and returns a structured JSON ready for downstream clinical use.

    Args:
        transcript: Raw or lightly processed text from a patient intake recording.

    Returns:
        A JSON string containing:
          - patient_name (str)
          - primary_symptoms (list[str])
          - duration (str)
          - severity_level (str): One of Low / Medium / High / Critical
          - recommended_triage (str): Clinical recommendation for the intake nurse.
          - cleaned_transcript (str): AI-corrected version of the original text.
    """
    if not transcript or not transcript.strip():
        return json.dumps({"error": "Transcript is empty. Nothing to analyze."})

    result = _analyze(transcript)
    return json.dumps(result, indent=2)


# ===========================================================================
# TOOL 3: build_fhir_bundle
# ===========================================================================
@mcp.tool()
def build_fhir_bundle(clinical_data_json: str) -> str:
    """
    Convert structured clinical intake data into a valid FHIR R4 Bundle.

    The bundle contains the following resources:
      - Patient      (name and generated ID)
      - Encounter    (clinical visit context, status: arrived)
      - Condition    (one resource per reported symptom)
      - Observation  (severity level as a coded FHIR value)
      - ClinicalImpression (triage recommendation)

    Args:
        clinical_data_json: A JSON string with the clinical data structure
                            produced by the `extract_clinical_data` tool.

    Returns:
        A FHIR R4 Bundle JSON string, ready for submission to any EHR system.
    """
    try:
        clinical_data = json.loads(clinical_data_json)
    except json.JSONDecodeError as e:
        return json.dumps({"error": f"Invalid JSON input: {e}"})

    if "error" in clinical_data:
        return json.dumps({"error": f"Cannot build FHIR from errored clinical data: {clinical_data['error']}"})

    bundle = _build_bundle(clinical_data)
    return json.dumps(bundle, indent=2)


# ===========================================================================
# TOOL 4: full_intake_pipeline  (STAR TOOL)
# ===========================================================================
@mcp.tool()
def full_intake_pipeline(file_path: str) -> str:
    """
    Run the complete Med-Triage Voice pipeline in a single call.

    This is the primary tool for the hackathon demo. Give it one audio file
    and receive a complete FHIR R4 Bundle with all clinical data extracted.

    Pipeline stages:
      Stage 1 → Whisper transcribes the audio file.
      Stage 2 → Gemini extracts structured clinical data from the transcript.
      Stage 3 → FHIR builder assembles a valid R4 Bundle.

    Args:
        file_path: Absolute or relative path to the patient audio file.

    Returns:
        A JSON string containing:
          - transcript (str): The cleaned patient transcript.
          - clinical_data (dict): The raw structured clinical extraction.
          - fhir_bundle (dict): The full FHIR R4 Bundle ready for EHR ingestion.
    """
    # Stage 1: Transcription
    if not os.path.exists(file_path):
        return json.dumps({"error": f"Audio file not found: {file_path}"})

    transcription_result = _transcribe(file_path)
    transcript = transcription_result.get("text", "")

    if not transcript:
        return json.dumps({"error": "Transcription returned empty text. Check the audio file."})

    # Stage 2: Clinical Data Extraction
    clinical_data = _analyze(transcript)

    # Use AI-cleaned transcript if available, mirror the existing triage.py behaviour
    cleaned_transcript = clinical_data.pop("cleaned_transcript", transcript)

    if "error" in clinical_data:
        return json.dumps({
            "transcript": cleaned_transcript,
            "error": f"Clinical extraction failed: {clinical_data['error']}",
            "clinical_data": clinical_data,
            "fhir_bundle": None,
        })

    # Stage 3: FHIR Bundle Assembly
    fhir_bundle = _build_bundle(clinical_data)

    return json.dumps({
        "transcript": cleaned_transcript,
        "clinical_data": clinical_data,
        "fhir_bundle": fhir_bundle,
    }, indent=2)


# ===========================================================================
# Entry Point
# ===========================================================================
if __name__ == "__main__":
    # Runs the server over stdio — the standard transport for MCP.
    # Claude Desktop and most MCP clients communicate via stdio by default.
    mcp.run(transport="stdio")
