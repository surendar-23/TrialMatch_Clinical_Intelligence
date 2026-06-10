"""
seed_dev_data.py  —  TrialMatch hackathon demo data seeder
==========================================================
Idempotent: uses INSERT IGNORE / ON DUPLICATE KEY UPDATE throughout.
Run from the trialmatch-backend/ directory:
    python scripts/seed_dev_data.py
"""

import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pymysql
import pymysql.cursors

# Load .env from trialmatch-backend/ if present
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    for line in _env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

# ---------------------------------------------------------------------------
# Connection settings — read from environment / .env
# ---------------------------------------------------------------------------
DB_CONFIG = dict(
    host=os.environ.get("DB_HOST", "localhost"),
    user=os.environ["DB_USER"],
    password=os.environ["DB_PASSWORD"],
    database=os.environ.get("DB_NAME", "clinical_trial_matching_nlp"),
    charset="utf8mb4",
    cursorclass=pymysql.cursors.DictCursor,
    autocommit=False,
)

# ---------------------------------------------------------------------------
# Counters for the summary table
# ---------------------------------------------------------------------------
counters: dict[str, int] = {}


def _track(table: str, n: int = 1) -> None:
    counters[table] = counters.get(table, 0) + n


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def execute(cur, sql: str, args=None) -> int:
    cur.execute(sql, args or ())
    return cur.rowcount


# ---------------------------------------------------------------------------
# Individual seed sections
# ---------------------------------------------------------------------------

def seed_patients(cur) -> None:
    """5 new patients: PT-2001 through PT-2005 (patient_id 4-8)."""
    rows = [
        (4, 1, 1, "PT-2001", "Marcus",  "Chen",   "1975-03-22", "male",   "Asian",                 "Not Hispanic"),
        (5, 1, 1, "PT-2002", "Elena",   "Rossi",  "1961-11-08", "female", "White",                  "Not Hispanic"),
        (6, 1, 1, "PT-2003", "David",   "Okafor", "1988-07-15", "male",   "Black or African American", "Not Hispanic"),
        (7, 1, 1, "PT-2004", "Sarah",   "Nwosu",  "1993-04-30", "female", "Black or African American", "Not Hispanic"),
        (8, 1, 1, "PT-2005", "James",   "Harper", "1952-12-01", "male",   "White",                  "Not Hispanic"),
    ]
    sql = """
        INSERT INTO patients
            (patient_id, organization_id, site_id, patient_public_id,
             first_name, last_name, date_of_birth, sex_at_birth, race, ethnicity)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            first_name = VALUES(first_name),
            last_name  = VALUES(last_name),
            date_of_birth = VALUES(date_of_birth),
            sex_at_birth  = VALUES(sex_at_birth),
            race          = VALUES(race),
            ethnicity     = VALUES(ethnicity)
    """
    n = 0
    for row in rows:
        n += execute(cur, sql, row)
    _track("patients", len(rows))


def seed_patient_identifiers(cur) -> None:
    """MRN identifiers for patients 4-8."""
    rows = [
        (4, 4, 1, "MRN", "MRN-2001", 1),
        (5, 5, 1, "MRN", "MRN-2002", 1),
        (6, 6, 1, "MRN", "MRN-2003", 1),
        (7, 7, 1, "MRN", "MRN-2004", 1),
        (8, 8, 1, "MRN", "MRN-2005", 1),
    ]
    sql = """
        INSERT INTO patient_identifiers
            (patient_identifier_id, patient_id, data_source_id,
             identifier_type, identifier_value, is_primary)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE is_primary = VALUES(is_primary)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("patient_identifiers", len(rows))


def seed_encounters(cur) -> None:
    """One office-visit encounter per new patient (encounter_id 4-8)."""
    rows = [
        (4,  4, 1, 1, "office_visit", "2026-05-20 09:00:00", "2026-05-20 09:45:00", "ENC-2001-1"),
        (5,  5, 1, 1, "office_visit", "2026-05-21 10:00:00", "2026-05-21 10:50:00", "ENC-2002-1"),
        (6,  6, 1, 1, "office_visit", "2026-05-22 11:00:00", "2026-05-22 11:45:00", "ENC-2003-1"),
        (7,  7, 1, 1, "office_visit", "2026-05-23 14:00:00", "2026-05-23 14:40:00", "ENC-2004-1"),
        (8,  8, 1, 1, "office_visit", "2026-05-24 08:30:00", "2026-05-24 09:15:00", "ENC-2005-1"),
    ]
    sql = """
        INSERT INTO encounters
            (encounter_id, patient_id, site_id, data_source_id, encounter_type,
             encounter_start, encounter_end, external_encounter_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            encounter_start = VALUES(encounter_start),
            encounter_end   = VALUES(encounter_end)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("encounters", len(rows))


def seed_conditions(cur) -> None:
    """
    Conditions for new patients.
      concept_id 1 = T2DM (SNOMED 44054006)
      concept_id 5 = MI   (SNOMED 22298006)

    PT-2001 (patient 4): T2DM active/confirmed
    PT-2002 (patient 5): T2DM active/confirmed
    PT-2003 (patient 6): T2DM active/confirmed + MI 2026-03-01 (recent, within 180 days)
    PT-2004 (patient 7): T2DM unconfirmed (suspected)
    PT-2005 (patient 8): T2DM active/confirmed
    """
    rows = [
        # cond_id, pt_id, enc_id, concept, code_raw, text_raw, clin_status, verif_status, onset, data_src
        (4,  4, 4, 1, "E11.9", "Type 2 diabetes mellitus", "active",    "confirmed",    "2012-03-01", 1),
        (5,  5, 5, 1, "E11.9", "Type 2 diabetes mellitus", "active",    "confirmed",    "2009-06-15", 1),
        (6,  6, 6, 1, "E11.9", "Type 2 diabetes mellitus", "active",    "confirmed",    "2019-11-20", 1),
        (7,  6, 6, 5, "I21.9", "Myocardial infarction",    "historical","confirmed",    "2026-03-01", 1),
        (8,  7, 7, 1, "E11.9", "Type 2 diabetes mellitus (suspected)", "active", "unconfirmed", None, 1),
        (9,  8, 8, 1, "E11.9", "Type 2 diabetes mellitus", "active",    "confirmed",    "2008-04-10", 1),
    ]
    sql = """
        INSERT INTO conditions
            (condition_id, patient_id, encounter_id, concept_id,
             diagnosis_code_raw, diagnosis_text_raw,
             clinical_status, verification_status, onset_date, data_source_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            clinical_status     = VALUES(clinical_status),
            verification_status = VALUES(verification_status),
            onset_date          = VALUES(onset_date)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("conditions", len(rows))


def seed_observations(cur) -> None:
    """
    HbA1c labs (concept_id 2, LOINC 4548-4) for patients with known values.
      PT-2001 (pt 4):  HbA1c 8.8%  — eligible
      PT-2002 (pt 5):  HbA1c 7.4%  — eligible
      PT-2003 (pt 6):  HbA1c 9.1%  — excluded by MI, but HbA1c present
      PT-2004 (pt 7):  no HbA1c    — needs review (missing data)
      PT-2005 (pt 8):  HbA1c 7.9%  — excluded by medication
    """
    rows = [
        # obs_id, pt_id, enc_id, concept_id, obs_type, val_num, val_text, unit,
        #   ref_lo, ref_hi, flag, effective_at, data_src
        (5, 4, 4, 2, "lab", 8.8, None, "%", 4.0, 5.6, "high",   "2026-05-20 08:30:00", 1),
        (6, 5, 5, 2, "lab", 7.4, None, "%", 4.0, 5.6, "high",   "2026-05-21 09:30:00", 1),
        (7, 6, 6, 2, "lab", 9.1, None, "%", 4.0, 5.6, "high",   "2026-05-22 10:30:00", 1),
        # PT-2004 intentionally has no HbA1c observation
        (8, 8, 8, 2, "lab", 7.9, None, "%", 4.0, 5.6, "high",   "2026-05-24 07:45:00", 1),
    ]
    sql = """
        INSERT INTO observations
            (observation_id, patient_id, encounter_id, concept_id,
             observation_type, value_number, value_text, unit,
             reference_range_low, reference_range_high, abnormal_flag,
             effective_at, data_source_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            value_number  = VALUES(value_number),
            unit          = VALUES(unit),
            abnormal_flag = VALUES(abnormal_flag),
            effective_at  = VALUES(effective_at)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("observations", len(rows))


def seed_medications(cur) -> None:
    """
    PT-2005 (patient 8): active pembrolizumab (concept_id 4).
    """
    rows = [
        # med_id, pt_id, enc_id, concept_id, text_raw, status, route, dose, freq, start, end, src
        (2, 8, 8, 4, "Pembrolizumab", "active", "IV", "200 mg", "Every 3 weeks", "2026-03-15", None, 1),
    ]
    sql = """
        INSERT INTO medications
            (medication_id, patient_id, encounter_id, concept_id,
             medication_text_raw, status, route, dose, frequency,
             start_date, end_date, data_source_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            status     = VALUES(status),
            start_date = VALUES(start_date),
            end_date   = VALUES(end_date)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("medications", len(rows))


def seed_trial_2(cur) -> None:
    """
    Trial 2: APEX-LUNG Phase 3 Immunotherapy Trial
    Cascades: trial → trial_version → trial_document → trial_document_sections
              → eligibility_criteria → criterion_rules → criterion_concepts
    """
    # --- trials ---
    execute(cur, """
        INSERT INTO trials
            (trial_id, owning_organization_id, registry_source, registry_id,
             trial_title, phase, therapeutic_area, trial_status)
        VALUES (2, 1, 'manual', 'NCT-APEX-001',
                'APEX-LUNG Phase 3 Immunotherapy Trial',
                'phase_3', 'Oncology', 'recruiting')
        ON DUPLICATE KEY UPDATE
            trial_title      = VALUES(trial_title),
            phase            = VALUES(phase),
            therapeutic_area = VALUES(therapeutic_area),
            trial_status     = VALUES(trial_status)
    """)
    _track("trials")

    # --- trial_versions ---
    execute(cur, """
        INSERT INTO trial_versions
            (trial_version_id, trial_id, version_label, protocol_number,
             protocol_date, version_status, source_hash, created_by_user_id)
        VALUES (2, 2, 'v1.0', 'APEX-LUNG-001', '2026-05-01', 'approved',
                %s, 1)
        ON DUPLICATE KEY UPDATE
            protocol_number = VALUES(protocol_number),
            protocol_date   = VALUES(protocol_date),
            version_status  = VALUES(version_status),
            source_hash     = VALUES(source_hash)
    """, (sha256("APEX-LUNG-001-v1.0"),))
    _track("trial_versions")

    # --- trial_sites ---
    execute(cur, """
        INSERT INTO trial_sites (trial_site_id, trial_id, site_id, site_trial_status)
        VALUES (2, 2, 1, 'open')
        ON DUPLICATE KEY UPDATE site_trial_status = VALUES(site_trial_status)
    """)
    _track("trial_sites")

    # --- trial_documents ---
    protocol_text = (
        "Inclusion Criteria: "
        "1. Age 18 years or older. "
        "2. Confirmed lung cancer diagnosis (ICD-10 C34.90). "
        "Exclusion Criteria: "
        "3. Prior pembrolizumab treatment. "
        "4. Myocardial infarction within 90 days."
    )
    execute(cur, """
        INSERT INTO trial_documents
            (trial_document_id, trial_version_id, document_type, document_title,
             document_text, source_uri, content_hash, uploaded_by_user_id)
        VALUES (2, 2, 'protocol', 'APEX-LUNG Phase 3 Immunotherapy Trial Protocol',
                %s, NULL, %s, 1)
        ON DUPLICATE KEY UPDATE
            document_text = VALUES(document_text),
            content_hash  = VALUES(content_hash)
    """, (protocol_text, sha256(protocol_text)))
    _track("trial_documents")

    # --- trial_document_sections ---
    execute(cur, """
        INSERT INTO trial_document_sections
            (trial_document_section_id, trial_document_id, section_type,
             section_heading, section_text, section_order)
        VALUES
            (3, 2, 'inclusion', 'Inclusion Criteria',
             'Age 18 years or older. Confirmed lung cancer diagnosis (ICD-10 C34.90).', 1),
            (4, 2, 'exclusion', 'Exclusion Criteria',
             'Prior pembrolizumab treatment. Myocardial infarction within 90 days.', 2)
        ON DUPLICATE KEY UPDATE section_text = VALUES(section_text)
    """)
    _track("trial_document_sections", 2)

    # --- eligibility_criteria ---
    execute(cur, """
        INSERT INTO eligibility_criteria
            (eligibility_criterion_id, trial_version_id, trial_document_section_id,
             criterion_order, polarity, criterion_type, raw_text, normalized_text,
             review_status, reviewed_by_user_id, reviewed_at)
        VALUES
            (6, 2, 3, 1, 'inclusion', 'demographic',
             'Age 18 years or older.',
             'Patient age must be at least 18 years.',
             'approved', 2, '2026-05-03 10:00:00'),
            (7, 2, 3, 2, 'inclusion', 'condition',
             'Confirmed lung cancer diagnosis (ICD-10 C34.90).',
             'Patient must have a confirmed diagnosis of lung cancer (C34.90).',
             'approved', 2, '2026-05-03 10:05:00'),
            (8, 2, 4, 1, 'exclusion', 'medication',
             'Prior pembrolizumab treatment.',
             'Exclude if patient has received pembrolizumab.',
             'approved', 2, '2026-05-03 10:10:00'),
            (9, 2, 4, 2, 'exclusion', 'condition',
             'Myocardial infarction within 90 days.',
             'Exclude if myocardial infarction occurred within 90 days.',
             'approved', 2, '2026-05-03 10:15:00')
        ON DUPLICATE KEY UPDATE
            raw_text        = VALUES(raw_text),
            normalized_text = VALUES(normalized_text),
            review_status   = VALUES(review_status)
    """)
    _track("eligibility_criteria", 4)

    # --- criterion_rules ---
    execute(cur, """
        INSERT INTO criterion_rules
            (criterion_rule_id, eligibility_criterion_id, concept_id,
             rule_type, operator_symbol, value_number, value_number_high,
             value_text, unit, lookback_days, logic_group,
             structured_rule, confidence_score)
        VALUES
            -- 1. Inclusion: Age >= 18
            (6, 6, NULL, 'min_age', '>=', 18.0, NULL, NULL, 'years', NULL,
             'INCL-AGE-2',
             '{"field":"patient_age_years","operator":">=","value":18}',
             0.9900),
            -- 2. Inclusion: Lung cancer present (concept_id 7 = C34.90)
            (7, 7, 7, 'diagnosis_present', 'present', NULL, NULL, NULL, NULL, NULL,
             'INCL-DX-LUNG',
             '{"source_table":"conditions","concept_code":"C34.90","required_status":"confirmed"}',
             0.9700),
            -- 3. Exclusion: Pembrolizumab absent (concept_id 4)
            (8, 8, 4, 'medication_absent', 'absent', NULL, NULL, NULL, NULL, NULL,
             'EXCL-MED-PEMB',
             '{"source_table":"medications","concept_code":"MED-PEMBROLIZUMAB","must_not_be_active":true}',
             0.9400),
            -- 4. Exclusion: MI absent within 90 days (concept_id 5)
            (9, 9, 5, 'diagnosis_absent', 'absent', NULL, NULL, NULL, NULL, 90,
             'EXCL-MI-90',
             '{"source_table":"conditions","concept_code":"22298006","must_be_absent_within_days":90}',
             0.9600)
        ON DUPLICATE KEY UPDATE
            structured_rule   = VALUES(structured_rule),
            confidence_score  = VALUES(confidence_score),
            lookback_days     = VALUES(lookback_days)
    """)
    _track("criterion_rules", 4)

    # --- criterion_concepts ---
    execute(cur, """
        INSERT INTO criterion_concepts
            (criterion_concept_id, eligibility_criterion_id, concept_id,
             mention_text, extraction_method, confidence_score)
        VALUES
            (5, 7, 7, 'lung cancer',    'nlp', 0.9700),
            (6, 8, 4, 'pembrolizumab',  'nlp', 0.9400),
            (7, 9, 5, 'Myocardial infarction', 'nlp', 0.9600)
        ON DUPLICATE KEY UPDATE confidence_score = VALUES(confidence_score)
    """)
    _track("criterion_concepts", 3)


def seed_screening_cohort_2(cur) -> None:
    """
    Cohort for Trial 2 (trial_version_id=2) with Marcus, Elena, David
    (patient_ids 4, 5, 6).
    """
    execute(cur, """
        INSERT INTO screening_cohorts
            (screening_cohort_id, trial_version_id, site_id, cohort_name,
             cohort_status, created_by_user_id)
        VALUES (2, 2, 1, 'APEX-LUNG May 2026 Screening Cohort', 'ready', 2)
        ON DUPLICATE KEY UPDATE cohort_status = VALUES(cohort_status)
    """)
    _track("screening_cohorts")

    rows = [
        (4, 2, 4, 2),  # cohort_patient_id, cohort_id, patient_id, added_by
        (5, 2, 5, 2),
        (6, 2, 6, 2),
    ]
    sql = """
        INSERT INTO cohort_patients
            (cohort_patient_id, screening_cohort_id, patient_id, added_by_user_id)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE added_by_user_id = VALUES(added_by_user_id)
    """
    for row in rows:
        execute(cur, sql, row)
    _track("cohort_patients", len(rows))


def call_audit_sp(cur) -> None:
    """Call sp_log_audit_event to record SEED_DATA_LOADED."""
    cur.callproc("sp_log_audit_event", (
        1,                          # actor_user_id  (admin)
        "SEED_DATA_LOADED",         # action
        "system",                   # entity_type
        None,                       # entity_id
        "Dev seed data loaded: 5 new patients (PT-2001–PT-2005), "
        "Trial 2 (APEX-LUNG) with 4 criteria, screening cohort 2.",
        None,                       # old_values
        json.dumps({                # new_values
            "patients_added": [4, 5, 6, 7, 8],
            "trial_added": 2,
            "cohort_added": 2,
        }),
        json.dumps({"script": "seed_dev_data.py", "version": "1.0"}),
        "REQ-SEED-DEV-001",         # request_id
        "127.0.0.1",                # ip_address
        "seed_dev_data.py",         # user_agent
    ))
    _track("audit_events (via sp_log_audit_event)")


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------

def print_summary() -> None:
    print()
    print("=" * 60)
    print("  TrialMatch Dev Seed — Summary")
    print("=" * 60)
    col1 = max(len(k) for k in counters) + 2 if counters else 30
    header = f"  {'Table / Object':<{col1}}  {'Rows upserted':>14}"
    print(header)
    print("  " + "-" * (col1 + 18))
    total = 0
    for table, count in sorted(counters.items()):
        print(f"  {table:<{col1}}  {count:>14}")
        total += count
    print("  " + "-" * (col1 + 18))
    print(f"  {'TOTAL':<{col1}}  {total:>14}")
    print("=" * 60)
    print()
    print("  Patient outcomes seeded:")
    outcomes = [
        ("PT-2001", "Marcus Chen",   "ELIGIBLE      (T2DM confirmed, HbA1c 8.8%)"),
        ("PT-2002", "Elena Rossi",   "ELIGIBLE      (T2DM confirmed, HbA1c 7.4%)"),
        ("PT-2003", "David Okafor",  "EXCLUDED      (MI 2026-03-01, within 180 days)"),
        ("PT-2004", "Sarah Nwosu",   "NEEDS REVIEW  (T2DM unconfirmed, HbA1c missing)"),
        ("PT-2005", "James Harper",  "EXCLUDED      (active pembrolizumab)"),
    ]
    for pid, name, outcome in outcomes:
        print(f"    {pid}  {name:<18}  {outcome}")
    print()
    print("  Trial 2 seeded: APEX-LUNG Phase 3 Immunotherapy Trial")
    print("    NCT-APEX-001 | phase_3 | Oncology | recruiting")
    print("    4 eligibility criteria (2 inclusion, 2 exclusion)")
    print()
    print("  Screening cohort 2: patients 4, 5, 6 (Marcus, Elena, David)")
    print()
    print("  Audit event logged via sp_log_audit_event (SEED_DATA_LOADED)")
    print("=" * 60)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("Connecting to MySQL …")
    try:
        conn = pymysql.connect(**DB_CONFIG)
    except pymysql.Error as exc:
        print(f"ERROR: Cannot connect to database: {exc}", file=sys.stderr)
        sys.exit(1)

    print("Connected. Seeding dev data …\n")

    try:
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")

            seed_patients(cur)
            print(f"  patients             … {counters.get('patients', 0)} rows")

            seed_patient_identifiers(cur)
            print(f"  patient_identifiers  … {counters.get('patient_identifiers', 0)} rows")

            seed_encounters(cur)
            print(f"  encounters           … {counters.get('encounters', 0)} rows")

            seed_conditions(cur)
            print(f"  conditions           … {counters.get('conditions', 0)} rows")

            seed_observations(cur)
            print(f"  observations         … {counters.get('observations', 0)} rows")

            seed_medications(cur)
            print(f"  medications          … {counters.get('medications', 0)} rows")

            seed_trial_2(cur)
            print(f"  trial 2 (+ versions/docs/criteria/rules) … done")

            seed_screening_cohort_2(cur)
            print(f"  screening_cohorts / cohort_patients … done")

            call_audit_sp(cur)
            print(f"  audit event logged   … done")

            cur.execute("SET FOREIGN_KEY_CHECKS = 1")

        conn.commit()
        print("\nAll changes committed.")

    except pymysql.Error as exc:
        conn.rollback()
        print(f"\nERROR during seeding — rolled back: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()

    print_summary()


if __name__ == "__main__":
    main()
