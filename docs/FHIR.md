# HL7 FHIR R4 export (M9.10)

A read-only FHIR R4 (4.0.1) API that exports one patient's finished record. It is
meant for record transfer to another system and for future ABDM work. It is **not
an ABDM integration**: there is no ABHA linking, no consent artefacts and no HIP/HIU
flows. Those need ABDM sandbox registration and credentials, which only the owner
can obtain (see "Owner decisions" below).

## Endpoints

All endpoints live under `/api/v1/fhir/R4` and return `application/fhir+json`.
Callers need the edition feature `fhir_api` (Hospital Advanced and Enterprise
editions) and the permission `fhir.read`, held by owner, admin and doctor.

| Request | Returns |
|---|---|
| `GET /metadata` | CapabilityStatement |
| `GET /Patient/{id}` | Patient |
| `GET /Patient?identifier=<system>\|<UHID>` | searchset Bundle, 0 or 1 match |
| `GET /Patient/{id}/$everything` | searchset Bundle: the Patient first, then every exported resource |

Every read, search and export is written to the audit log (`fhir.read`,
`fhir.search`, `fhir.export`), and these paths are also covered by the PHI-read
audit.

## What is exported

| HMS data | FHIR resource | Coding |
|---|---|---|
| Patient | Patient | identifier system `urn:aditya-bionova-hms:<org>:uhid` |
| Recorded allergies (free text) | AllergyIntolerance | text only, verification "unconfirmed" |
| OPD consultation | Encounter (class AMB) | — |
| IPD admission | Encounter (class IMP) | — |
| Vital signs | Observation (vital-signs) | LOINC: BP panel 85354-9 (8480-6 / 8462-4), pulse 8867-4, temperature 8310-5, SpO2 59408-5, respiratory rate 9279-1, weight 29463-7, height 8302-2; UCUM units |
| Point-of-care glucose | Observation (laboratory) | LOINC 2339-0, mg/dL |
| Diagnosis | Condition (encounter-diagnosis) | ICD-10 coding only when the code looks like ICD-10; text otherwise |
| Signed prescription items | MedicationRequest (active, order) | medicine as text; dosage as text |
| Released lab results | DiagnosticReport and Observation (laboratory) | local test codes (`urn:aditya-bionova-hms:lab-test`); interpretation H/L/AA/A/N |

Only finished records are exported: draft and superseded prescriptions and
unreleased lab results are never included.

## Verification

`apps/api/tests/test_m910_fhir_devices.py` checks the export:

- It validates the whole `$everything` Bundle and the Patient against the **R4B**
  models of `fhir.resources` 8.4 (a test-only dependency). Those models check
  structure, types, required elements and cardinality. R4B is the closest
  available model set; the API declares 4.0.1.
- Every internal `subject`, `patient` and `encounter` reference must resolve
  inside the bundle.
- It checks the expected LOINC and ICD-10 codes.
- It checks that drafts are excluded, the permission and edition gates, tenant
  isolation and the audit events.

The validator rejects a malformed or incomplete resource, for example an
Observation without `status`.

**Not done:** validation with the official HL7 Java validator, which could not
download its packages from this environment, and conformance testing against the
Indian NRCeS / ABDM implementation guides.

## Owner decisions

- **ABDM sandbox.** Registration, client id and secret, and a decision on which
  roles to implement (HIP, HIU, ABHA creation).
- **ICD-10 / SNOMED CT.** The licence and terminology choice for coded diagnoses
  (SNOMED CT for India is free through NRCeS, but needs registration).
