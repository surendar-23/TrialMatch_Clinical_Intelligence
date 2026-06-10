"""ORM model package — re-exports all model classes for convenient top-level imports.

Usage::

    from app.db.models import Trial, Patient, User, AuditEvent, ...
"""

from app.db.models.iam import (
    Organization,
    Site,
    User,
    Role,
    UserRole,
    DataSource,
)

from app.db.models.terminology import (
    CodeSystem,
    Concept,
    ConceptMapping,
    UnitMapping,
)

from app.db.models.patients import (
    Patient,
    PatientIdentifier,
    Encounter,
    Condition,
    Observation,
    Medication,
    Procedure,
    Allergy,
    ClinicalDocument,
    DocumentMention,
)

from app.db.models.trials import (
    Trial,
    TrialVersion,
    TrialSite,
    TrialDocument,
    TrialDocumentSection,
    EligibilityCriterion,
    CriterionRule,
    CriterionConcept,
)

from app.db.models.nlp import (
    ModelVersion,
    ParserRun,
    ParserOutput,
)

from app.db.models.matching import (
    ScreeningCohort,
    CohortPatient,
    MatchRun,
    PatientMatch,
    CriterionEvaluation,
    EvidenceLink,
    MissingDataItem,
    ScreeningFlag,
    ReviewTask,
    ReviewerDecision,
    PatientConsent,
)

from app.db.models.audit import (
    AuditEvent,
    ElectronicSignature,
    DataSnapshot,
    AccessLog,
)

__all__ = [
    # iam
    "Organization",
    "Site",
    "User",
    "Role",
    "UserRole",
    "DataSource",
    # terminology
    "CodeSystem",
    "Concept",
    "ConceptMapping",
    "UnitMapping",
    # patients
    "Patient",
    "PatientIdentifier",
    "Encounter",
    "Condition",
    "Observation",
    "Medication",
    "Procedure",
    "Allergy",
    "ClinicalDocument",
    "DocumentMention",
    # trials
    "Trial",
    "TrialVersion",
    "TrialSite",
    "TrialDocument",
    "TrialDocumentSection",
    "EligibilityCriterion",
    "CriterionRule",
    "CriterionConcept",
    # nlp
    "ModelVersion",
    "ParserRun",
    "ParserOutput",
    # matching
    "ScreeningCohort",
    "CohortPatient",
    "MatchRun",
    "PatientMatch",
    "CriterionEvaluation",
    "EvidenceLink",
    "MissingDataItem",
    "ScreeningFlag",
    "ReviewTask",
    "ReviewerDecision",
    "PatientConsent",
    # audit
    "AuditEvent",
    "ElectronicSignature",
    "DataSnapshot",
    "AccessLog",
]
