"""
FHIR R4 Resource Builders
==========================
Individual builder functions for each FHIR R4 resource type.
Each function takes the relevant piece of clinical data and returns
a properly structured FHIR resource dictionary.

FHIR R4 Spec Reference: https://hl7.org/fhir/R4/
"""

import uuid
from datetime import datetime, timezone


def _now_iso() -> str:
    """Return current UTC time in FHIR-compliant ISO 8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_id() -> str:
    """Generate a new UUID for a FHIR resource."""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# SEVERITY LEVEL → FHIR SNOMED CODE MAPPING
# We map our internal severity strings to SNOMED-CT coded values,
# which is the standard coding system for clinical severity in FHIR.
# ---------------------------------------------------------------------------
SEVERITY_SNOMED_MAP = {
    "low": {
        "system": "http://snomed.info/sct",
        "code": "255604002",
        "display": "Mild (qualifier value)",
    },
    "medium": {
        "system": "http://snomed.info/sct",
        "code": "6736007",
        "display": "Moderate (severity modifier)",
    },
    "high": {
        "system": "http://snomed.info/sct",
        "code": "24484000",
        "display": "Severe (severity modifier)",
    },
    "critical": {
        "system": "http://snomed.info/sct",
        "code": "75540009",
        "display": "High (qualifier value) / Critical",
    },
}


def build_patient(patient_name: str, patient_id: str) -> dict:
    """
    Build a FHIR R4 Patient resource.

    Args:
        patient_name: The patient's full name extracted from the transcript.
        patient_id:   A UUID to use as the logical resource ID.

    Returns:
        A FHIR R4 Patient resource dict.
    """
    name_parts = patient_name.strip().split(" ", 1)
    family = name_parts[-1] if len(name_parts) > 1 else patient_name
    given = [name_parts[0]] if len(name_parts) > 1 else []

    return {
        "resourceType": "Patient",
        "id": patient_id,
        "meta": {
            "profile": ["http://hl7.org/fhir/StructureDefinition/Patient"],
            "lastUpdated": _now_iso(),
        },
        "text": {
            "status": "generated",
            "div": f'<div xmlns="http://www.w3.org/1999/xhtml">Patient: {patient_name}</div>',
        },
        "name": [
            {
                "use": "official",
                "text": patient_name,
                "family": family,
                "given": given,
            }
        ],
    }


def build_encounter(encounter_id: str, patient_id: str) -> dict:
    """
    Build a FHIR R4 Encounter resource representing this clinical intake event.

    Args:
        encounter_id: UUID for this encounter.
        patient_id:   UUID of the Patient resource this encounter belongs to.

    Returns:
        A FHIR R4 Encounter resource dict.
    """
    return {
        "resourceType": "Encounter",
        "id": encounter_id,
        "meta": {
            "lastUpdated": _now_iso(),
        },
        "status": "arrived",
        "class": {
            # AMB = ambulatory (outpatient)
            "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
            "code": "AMB",
            "display": "ambulatory",
        },
        "type": [
            {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "11429006",
                        "display": "Consultation",
                    }
                ],
                "text": "Clinical Intake via Voice Recording",
            }
        ],
        "subject": {"reference": f"Patient/{patient_id}"},
        "period": {"start": _now_iso()},
        "reasonCode": [
            {
                "text": "Automated voice-based clinical intake via Med-Triage Voice AI system"
            }
        ],
    }


def build_condition(symptom: str, condition_id: str, patient_id: str, encounter_id: str, duration: str) -> dict:
    """
    Build a FHIR R4 Condition resource for a single symptom.

    Args:
        symptom:      The symptom text string (e.g. "Severe stomach cramps").
        condition_id: UUID for this Condition resource.
        patient_id:   UUID of the related Patient.
        encounter_id: UUID of the related Encounter.
        duration:     Onset/duration text (e.g. "Since last night").

    Returns:
        A FHIR R4 Condition resource dict.
    """
    return {
        "resourceType": "Condition",
        "id": condition_id,
        "meta": {
            "lastUpdated": _now_iso(),
        },
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                    "display": "Active",
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": "unconfirmed",
                    "display": "Unconfirmed",
                }
            ]
        },
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                        "code": "problem-list-item",
                        "display": "Problem List Item",
                    }
                ]
            }
        ],
        "code": {
            "text": symptom,
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "onsetString": duration if duration and duration.lower() != "unknown" else "Not specified",
        "recordedDate": _now_iso(),
    }


def build_severity_observation(
    severity_level: str, observation_id: str, patient_id: str, encounter_id: str
) -> dict:
    """
    Build a FHIR R4 Observation resource representing the AI-assessed severity level.

    Args:
        severity_level: One of Low / Medium / High / Critical (case-insensitive).
        observation_id: UUID for this Observation resource.
        patient_id:     UUID of the related Patient.
        encounter_id:   UUID of the related Encounter.

    Returns:
        A FHIR R4 Observation resource dict.
    """
    snomed = SEVERITY_SNOMED_MAP.get(
        severity_level.lower(),
        {
            "system": "http://snomed.info/sct",
            "code": "unknown",
            "display": severity_level,
        },
    )

    return {
        "resourceType": "Observation",
        "id": observation_id,
        "meta": {
            "lastUpdated": _now_iso(),
        },
        "status": "preliminary",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "exam",
                        "display": "Exam",
                    }
                ]
            }
        ],
        "code": {
            "coding": [
                {
                    "system": "http://loinc.org",
                    "code": "11283-9",
                    # Official LOINC display name (validated against validator.fhir.org)
                    "display": "Acuity assessment",
                }
            ],
            "text": "AI-Assessed Triage Severity",
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "effectiveDateTime": _now_iso(),
        "valueCodeableConcept": {
            "coding": [snomed],
            "text": severity_level.capitalize(),
        },
        "note": [
            {
                "text": (
                    "Severity assessment generated automatically by the Med-Triage Voice AI pipeline "
                    "(faster-whisper + Google Gemini). Not a substitute for clinical evaluation."
                )
            }
        ],
    }


def build_clinical_impression(
    triage_recommendation: str,
    impression_id: str,
    patient_id: str,
    encounter_id: str,
) -> dict:
    """
    Build a FHIR R4 ClinicalImpression resource for the AI triage recommendation.

    Args:
        triage_recommendation: Full triage recommendation text from Gemini.
        impression_id:         UUID for this ClinicalImpression resource.
        patient_id:            UUID of the related Patient.
        encounter_id:          UUID of the related Encounter.

    Returns:
        A FHIR R4 ClinicalImpression resource dict.
    """
    return {
        "resourceType": "ClinicalImpression",
        "id": impression_id,
        "meta": {
            "lastUpdated": _now_iso(),
        },
        "status": "completed",
        "description": "AI-generated triage recommendation from Med-Triage Voice",
        "subject": {"reference": f"Patient/{patient_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "date": _now_iso(),
        "summary": triage_recommendation,
        "note": [
            {
                "text": (
                    "This ClinicalImpression was generated automatically by the Med-Triage Voice system. "
                    "It is intended as a decision-support aid for clinical staff and does not replace "
                    "professional medical judgment."
                )
            }
        ],
    }
