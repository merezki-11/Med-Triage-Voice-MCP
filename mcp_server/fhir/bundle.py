"""
FHIR R4 Bundle Assembler
=========================
Takes the structured clinical data dict (output of analysis.py / Gemini)
and assembles it into a single FHIR R4 Bundle of type "collection".

This is what gets returned by the `build_fhir_bundle` and
`full_intake_pipeline` MCP tools.
"""

import uuid
from datetime import datetime, timezone

from mcp_server.fhir.resources import (
    _new_id,
    _now_iso,
    build_patient,
    build_encounter,
    build_condition,
    build_severity_observation,
    build_clinical_impression,
)


def build_fhir_bundle(clinical_data: dict) -> dict:
    """
    Assemble a complete FHIR R4 Bundle from structured clinical intake data.

    Args:
        clinical_data: Dict produced by analyze_clinical_text() containing:
                       - patient_name (str)
                       - primary_symptoms (list[str])
                       - duration (str)
                       - severity_level (str)
                       - recommended_triage (str)

    Returns:
        A FHIR R4 Bundle dict of type "collection" containing:
        Patient, Encounter, Condition(s), Observation, ClinicalImpression.
    """
    # ------------------------------------------------------------------
    # 1. Generate stable UUIDs for all resources in this bundle
    # ------------------------------------------------------------------
    patient_id = _new_id()
    encounter_id = _new_id()
    observation_id = _new_id()
    impression_id = _new_id()

    # ------------------------------------------------------------------
    # 2. Extract fields from clinical data (with safe fallbacks)
    # ------------------------------------------------------------------
    patient_name = clinical_data.get("patient_name", "Unknown")
    symptoms = clinical_data.get("primary_symptoms", [])
    duration = clinical_data.get("duration", "Unknown")
    severity = clinical_data.get("severity_level", "Unknown")
    triage = clinical_data.get("recommended_triage", "No recommendation provided.")

    # ------------------------------------------------------------------
    # 3. Build individual FHIR resources
    # ------------------------------------------------------------------
    patient_resource = build_patient(patient_name, patient_id)
    encounter_resource = build_encounter(encounter_id, patient_id)
    observation_resource = build_severity_observation(severity, observation_id, patient_id, encounter_id)
    impression_resource = build_clinical_impression(triage, impression_id, patient_id, encounter_id)

    # Build one Condition per symptom
    condition_entries = []
    for symptom in symptoms:
        cond_id = _new_id()
        condition = build_condition(symptom, cond_id, patient_id, encounter_id, duration)
        condition_entries.append({
            "fullUrl": f"urn:uuid:{cond_id}",
            "resource": condition,
        })

    # ------------------------------------------------------------------
    # 4. Assemble everything into a FHIR Bundle
    # ------------------------------------------------------------------
    bundle_id = _new_id()

    # Core entries (always present)
    core_entries = [
        {"fullUrl": f"urn:uuid:{patient_id}",     "resource": patient_resource},
        {"fullUrl": f"urn:uuid:{encounter_id}",   "resource": encounter_resource},
        {"fullUrl": f"urn:uuid:{observation_id}", "resource": observation_resource},
        {"fullUrl": f"urn:uuid:{impression_id}",  "resource": impression_resource},
    ]

    all_entries = core_entries + condition_entries

    bundle = {
        "resourceType": "Bundle",
        "id": bundle_id,
        "meta": {
            "lastUpdated": _now_iso(),
            "tag": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationValue",
                    "code": "SUBSETTED",
                    # Must match the official SUBSETTED display exactly (lowercase)
                    "display": "subsetted",
                }
            ],
        },
        "type": "collection",
        "timestamp": _now_iso(),
        # NOTE: 'total' is only valid on 'searchset' and 'history' bundles (FHIR bdl-1 constraint).
        # Removed from 'collection' type to pass FHIR R4 validation.
        "entry": all_entries,
    }

    return bundle
