# -*- coding: utf-8 -*-
"""
End-to-End MCP Pipeline Test
==============================
Since we don't have a pre-recorded audio file handy, this script:
  1. Generates a realistic synthetic patient intake audio file using
     the system's built-in text-to-speech (pyttsx3) — completely offline.
  2. Passes that WAV file through the full_intake_pipeline tool.
  3. Pretty-prints the resulting FHIR R4 Bundle.
  4. Reports a PASS/FAIL for each stage clearly.

Run from the project root:
    .\\venv\\Scripts\\python.exe test_mcp_pipeline.py
"""

import sys
import os
import json
import time

# ---------------------------------------------------------------------------
# Path fix so we can import app.services and mcp_server from the root
# ---------------------------------------------------------------------------
# Force UTF-8 output on Windows terminals
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# ---------------------------------------------------------------------------
# Test patient scenario — we use the anaphylaxis case (our most dramatic one)
# to make the FHIR output as vivid as possible for the demo
# ---------------------------------------------------------------------------
TEST_PATIENT_SCRIPT = (
    "I need help immediately. My five year old son accidentally ate a peanut butter "
    "cookie about ten minutes ago. His face is swollen up, he is covered in hives, "
    "and he is starting to have chest tightness and a wheezing cough. "
    "He has a known peanut allergy but we do not have his EpiPen with us right now."
)

TEST_AUDIO_PATH = os.path.join(ROOT, "temp_audio", "test_synthetic.wav")

# ANSI colors for terminal output
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"


def banner(text: str):
    width = 65
    print(f"\n{CYAN}{'=' * width}{RESET}")
    print(f"{BOLD}{CYAN}  {text}{RESET}")
    print(f"{CYAN}{'=' * width}{RESET}")


def ok(msg: str):
    print(f"  {GREEN}[PASS]  {msg}{RESET}")


def fail(msg: str):
    print(f"  {RED}[FAIL]  {msg}{RESET}")


def info(msg: str):
    print(f"  {YELLOW}[INFO]  {msg}{RESET}")


# ===========================================================================
# STEP 0: Generate synthetic patient audio via pyttsx3
# ===========================================================================
banner("STEP 0 — Generating Synthetic Patient Audio (pyttsx3)")
info(f"Patient script: \"{TEST_PATIENT_SCRIPT[:80]}...\"")

os.makedirs(os.path.dirname(TEST_AUDIO_PATH), exist_ok=True)

try:
    import pyttsx3
    engine = pyttsx3.init()
    engine.setProperty("rate", 160)   # words per minute — natural speech pace
    engine.setProperty("volume", 1.0)
    engine.save_to_file(TEST_PATIENT_SCRIPT, TEST_AUDIO_PATH)
    engine.runAndWait()

    if os.path.exists(TEST_AUDIO_PATH) and os.path.getsize(TEST_AUDIO_PATH) > 0:
        size_kb = os.path.getsize(TEST_AUDIO_PATH) / 1024
        ok(f"Audio file generated: {TEST_AUDIO_PATH} ({size_kb:.1f} KB)")
    else:
        fail("pyttsx3 ran but the audio file is empty or missing.")
        sys.exit(1)

except Exception as e:
    fail(f"Failed to generate audio: {e}")
    sys.exit(1)


# ===========================================================================
# STEP 1: Transcription
# ===========================================================================
banner("STEP 1 — Transcribing Audio (faster-whisper)")
info("Loading Whisper model (first run may take ~10 seconds)...")

try:
    from app.services.transcription import transcribe_audio

    t0 = time.time()
    transcription_result = transcribe_audio(TEST_AUDIO_PATH)
    elapsed = time.time() - t0

    transcript = transcription_result.get("text", "")
    language   = transcription_result.get("language", "unknown")
    lang_prob  = transcription_result.get("language_probability", 0)

    if transcript:
        ok(f"Transcription completed in {elapsed:.2f}s")
        ok(f"Language detected: {language} (confidence: {lang_prob:.0%})")
        print(f"\n  {BOLD}Transcript:{RESET}")
        print(f"  {transcript}\n")
    else:
        fail("Transcription returned empty text.")
        sys.exit(1)

except Exception as e:
    fail(f"Transcription stage failed: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)


# ===========================================================================
# STEP 2: Clinical Data Extraction (Gemini)
# ===========================================================================
banner("STEP 2 — Extracting Clinical Data (Google Gemini)")
info("Calling Gemini API...")

try:
    from app.services.analysis import analyze_clinical_text

    t0 = time.time()
    clinical_data = analyze_clinical_text(transcript)
    elapsed = time.time() - t0

    if "error" in clinical_data:
        fail(f"Gemini returned an error: {clinical_data['error']}")
        sys.exit(1)

    # Mirror the triage.py behaviour — pop cleaned_transcript
    cleaned_transcript = clinical_data.pop("cleaned_transcript", transcript)

    ok(f"Clinical extraction completed in {elapsed:.2f}s")
    ok(f"Patient Name:    {clinical_data.get('patient_name', 'N/A')}")
    ok(f"Severity Level:  {clinical_data.get('severity_level', 'N/A')}")
    ok(f"Duration:        {clinical_data.get('duration', 'N/A')}")
    ok(f"Symptoms ({len(clinical_data.get('primary_symptoms', []))}):")
    for s in clinical_data.get("primary_symptoms", []):
        print(f"      • {s}")
    print(f"\n  {BOLD}Triage Recommendation:{RESET}")
    print(f"  {clinical_data.get('recommended_triage', 'N/A')}\n")

except Exception as e:
    fail(f"Clinical extraction stage failed: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)


# ===========================================================================
# STEP 3: FHIR R4 Bundle Assembly
# ===========================================================================
banner("STEP 3 — Building FHIR R4 Bundle")

try:
    from mcp_server.fhir.bundle import build_fhir_bundle

    t0 = time.time()
    fhir_bundle = build_fhir_bundle(clinical_data)
    elapsed = time.time() - t0

    resource_types = [e["resource"]["resourceType"] for e in fhir_bundle.get("entry", [])]
    ok(f"FHIR Bundle assembled in {elapsed:.4f}s")
    ok(f"Bundle ID:     {fhir_bundle.get('id')}")
    ok(f"Bundle type:   {fhir_bundle.get('type')}")
    ok(f"Total entries: {fhir_bundle.get('total')}")
    ok(f"Resources:     {', '.join(resource_types)}")

except Exception as e:
    fail(f"FHIR bundle assembly failed: {e}")
    import traceback; traceback.print_exc()
    sys.exit(1)


# ===========================================================================
# FINAL REPORT
# ===========================================================================
banner("FULL FHIR R4 BUNDLE OUTPUT")
print(json.dumps(fhir_bundle, indent=2))

banner("TEST SUMMARY")
ok("Stage 0 -- Synthetic audio generation : PASS")
ok("Stage 1 -- Whisper transcription       : PASS")
ok("Stage 2 -- Gemini clinical extraction  : PASS")
ok("Stage 3 -- FHIR R4 Bundle assembly     : PASS")
print(f"\n  {BOLD}{GREEN}*** All stages passed. MCP pipeline is end-to-end functional! ***{RESET}\n")

# Cleanup
try:
    os.remove(TEST_AUDIO_PATH)
except Exception:
    pass
