from __future__ import annotations

import datetime
from typing import Any

import structlog
from fastapi import APIRouter, Query, Request, status
from sqlalchemy import text

from app.api.deps import DBSession
from app.core.exceptions import NotFoundError

log = structlog.get_logger()

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

async def _get_patient_or_404(db: DBSession, patient_id: int) -> dict[str, Any]:
    row = (await db.execute(
        text("SELECT * FROM patients WHERE patient_id = :pid"),
        {"pid": patient_id},
    )).mappings().first()
    if row is None:
        raise NotFoundError(f"Patient {patient_id} not found", patient_id=patient_id)
    return dict(row)


async def _log_phi_access(
    db: DBSession,
    patient_id: int,
    request: Request,
) -> None:
    """Insert a row into access_logs for PHI read events."""
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    await db.execute(
        text(
            "INSERT INTO access_logs "
            "(patient_id, access_type, access_reason, ip_address, user_agent) "
            "VALUES (:patient_id, 'api_read', 'GET /patients/{patient_id}', :ip, :ua)"
        ),
        {"patient_id": patient_id, "ip": ip, "ua": user_agent},
    )
    await db.commit()


# ---------------------------------------------------------------------------
# POST /
# ---------------------------------------------------------------------------

@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    summary="Create a patient record",
    description=(
        "Inserts a new row into `patients`. The `organization_id` field is required. "
        "Returns the created patient."
    ),
)
async def create_patient(
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    result = await db.execute(
        text(
            "INSERT INTO patients "
            "(organization_id, site_id, patient_public_id, first_name, last_name, "
            "date_of_birth, sex_at_birth, gender_identity, race, ethnicity) "
            "VALUES (:organization_id, :site_id, :patient_public_id, :first_name, "
            ":last_name, :date_of_birth, :sex_at_birth, :gender_identity, :race, :ethnicity)"
        ),
        {
            "organization_id": payload["organization_id"],
            "site_id": payload.get("site_id"),
            "patient_public_id": payload["patient_public_id"],
            "first_name": payload.get("first_name"),
            "last_name": payload.get("last_name"),
            "date_of_birth": payload.get("date_of_birth"),
            "sex_at_birth": payload.get("sex_at_birth", "unknown"),
            "gender_identity": payload.get("gender_identity"),
            "race": payload.get("race"),
            "ethnicity": payload.get("ethnicity"),
        },
    )
    patient_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("patient.created", patient_id=patient_id)
    return await _get_patient_or_404(db, patient_id)


# ---------------------------------------------------------------------------
# GET /
# ---------------------------------------------------------------------------

@router.get(
    "/",
    status_code=status.HTTP_200_OK,
    summary="List patients",
    description="Returns a paginated list of patients. Optionally filter by organization_id.",
)
async def list_patients(
    db: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    organization_id: int | None = Query(default=None, description="Filter by organization"),
) -> dict[str, Any]:
    offset = (page - 1) * page_size
    where = "WHERE organization_id = :org_id" if organization_id else ""
    params: dict[str, Any] = {"limit": page_size, "offset": offset}
    if organization_id:
        params["org_id"] = organization_id

    rows = (await db.execute(
        text(f"SELECT * FROM patients {where} ORDER BY patient_id DESC LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()

    total_row = (await db.execute(
        text(f"SELECT COUNT(*) AS cnt FROM patients {where}"),
        {"org_id": organization_id} if organization_id else {},
    )).mappings().first()
    total: int = int(total_row["cnt"]) if total_row else 0  # type: ignore[index]

    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------------------
# GET /{patient_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{patient_id}",
    status_code=status.HTTP_200_OK,
    summary="Get a patient with clinical summary",
    description=(
        "Returns the patient record plus aggregate counts for conditions, "
        "observations, and medications. Logs the access to `access_logs`."
    ),
)
async def get_patient(
    patient_id: int,
    request: Request,
    db: DBSession,
) -> dict[str, Any]:
    patient = await _get_patient_or_404(db, patient_id)

    # Clinical summary — counts of clinical fact tables
    condition_count = (await db.execute(
        text("SELECT COUNT(*) AS cnt FROM conditions WHERE patient_id = :pid"),
        {"pid": patient_id},
    )).scalar_one()
    observation_count = (await db.execute(
        text("SELECT COUNT(*) AS cnt FROM observations WHERE patient_id = :pid"),
        {"pid": patient_id},
    )).scalar_one()
    medication_count = (await db.execute(
        text("SELECT COUNT(*) AS cnt FROM medications WHERE patient_id = :pid"),
        {"pid": patient_id},
    )).scalar_one()

    patient["clinical_summary"] = {
        "condition_count": int(condition_count or 0),
        "observation_count": int(observation_count or 0),
        "medication_count": int(medication_count or 0),
    }

    # Log PHI access (fire-and-forget; commit inside helper)
    await _log_phi_access(db, patient_id, request)
    log.info("patient.accessed", patient_id=patient_id, ip=request.client.host if request.client else None)
    return patient


# ---------------------------------------------------------------------------
# POST /{patient_id}/conditions
# ---------------------------------------------------------------------------

@router.post(
    "/{patient_id}/conditions",
    status_code=status.HTTP_201_CREATED,
    summary="Add a condition fact to a patient",
    description=(
        "Inserts a row into `conditions` for the given patient. "
        "Requires `concept_id`; other fields are optional."
    ),
)
async def add_condition(
    patient_id: int,
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    await _get_patient_or_404(db, patient_id)

    result = await db.execute(
        text(
            "INSERT INTO conditions "
            "(patient_id, encounter_id, concept_id, diagnosis_code_raw, "
            "diagnosis_text_raw, clinical_status, verification_status, "
            "onset_date, resolution_date, data_source_id) "
            "VALUES (:patient_id, :encounter_id, :concept_id, :diagnosis_code_raw, "
            ":diagnosis_text_raw, :clinical_status, :verification_status, "
            ":onset_date, :resolution_date, :data_source_id)"
        ),
        {
            "patient_id": patient_id,
            "encounter_id": payload.get("encounter_id"),
            "concept_id": payload["concept_id"],
            "diagnosis_code_raw": payload.get("diagnosis_code_raw"),
            "diagnosis_text_raw": payload.get("diagnosis_text_raw"),
            "clinical_status": payload.get("clinical_status", "unknown"),
            "verification_status": payload.get("verification_status", "unknown"),
            "onset_date": payload.get("onset_date"),
            "resolution_date": payload.get("resolution_date"),
            "data_source_id": payload.get("data_source_id"),
        },
    )
    condition_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("patient.condition.added", patient_id=patient_id, condition_id=condition_id)

    row = (await db.execute(
        text("SELECT * FROM conditions WHERE condition_id = :cid"),
        {"cid": condition_id},
    )).mappings().first()
    return dict(row)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# POST /{patient_id}/observations
# ---------------------------------------------------------------------------

@router.post(
    "/{patient_id}/observations",
    status_code=status.HTTP_201_CREATED,
    summary="Add a lab or vital observation to a patient",
    description=(
        "Inserts a row into `observations`. "
        "The `concept_id` and `effective_at` fields are required."
    ),
)
async def add_observation(
    patient_id: int,
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    await _get_patient_or_404(db, patient_id)

    result = await db.execute(
        text(
            "INSERT INTO observations "
            "(patient_id, encounter_id, concept_id, observation_type, "
            "value_number, value_text, unit, reference_range_low, "
            "reference_range_high, abnormal_flag, effective_at, data_source_id) "
            "VALUES (:patient_id, :encounter_id, :concept_id, :observation_type, "
            ":value_number, :value_text, :unit, :reference_range_low, "
            ":reference_range_high, :abnormal_flag, :effective_at, :data_source_id)"
        ),
        {
            "patient_id": patient_id,
            "encounter_id": payload.get("encounter_id"),
            "concept_id": payload["concept_id"],
            "observation_type": payload.get("observation_type", "lab"),
            "value_number": payload.get("value_number"),
            "value_text": payload.get("value_text"),
            "unit": payload.get("unit"),
            "reference_range_low": payload.get("reference_range_low"),
            "reference_range_high": payload.get("reference_range_high"),
            "abnormal_flag": payload.get("abnormal_flag", "unknown"),
            "effective_at": payload["effective_at"],
            "data_source_id": payload.get("data_source_id"),
        },
    )
    observation_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("patient.observation.added", patient_id=patient_id, observation_id=observation_id)

    row = (await db.execute(
        text("SELECT * FROM observations WHERE observation_id = :oid"),
        {"oid": observation_id},
    )).mappings().first()
    return dict(row)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# POST /{patient_id}/medications
# ---------------------------------------------------------------------------

@router.post(
    "/{patient_id}/medications",
    status_code=status.HTTP_201_CREATED,
    summary="Add a medication fact to a patient",
    description=(
        "Inserts a row into `medications`. "
        "The `concept_id` field is required."
    ),
)
async def add_medication(
    patient_id: int,
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    await _get_patient_or_404(db, patient_id)

    result = await db.execute(
        text(
            "INSERT INTO medications "
            "(patient_id, encounter_id, concept_id, medication_text_raw, "
            "status, route, dose, frequency, start_date, end_date, data_source_id) "
            "VALUES (:patient_id, :encounter_id, :concept_id, :medication_text_raw, "
            ":status, :route, :dose, :frequency, :start_date, :end_date, :data_source_id)"
        ),
        {
            "patient_id": patient_id,
            "encounter_id": payload.get("encounter_id"),
            "concept_id": payload["concept_id"],
            "medication_text_raw": payload.get("medication_text_raw"),
            "status": payload.get("status", "unknown"),
            "route": payload.get("route"),
            "dose": payload.get("dose"),
            "frequency": payload.get("frequency"),
            "start_date": payload.get("start_date"),
            "end_date": payload.get("end_date"),
            "data_source_id": payload.get("data_source_id"),
        },
    )
    medication_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("patient.medication.added", patient_id=patient_id, medication_id=medication_id)

    row = (await db.execute(
        text("SELECT * FROM medications WHERE medication_id = :mid"),
        {"mid": medication_id},
    )).mappings().first()
    return dict(row)  # type: ignore[arg-type]
