from enum import StrEnum


class LifecycleState(StrEnum):
    IN_PROGRESS = "in_progress"
    # CV sent to the position: "Confirm applied" in the Review queue, or the details panel.
    APPLIED = "applied"
    SKIPPED = "skipped"
    REJECTED = "rejected"

    @classmethod
    def _missing_(cls, value: object) -> "LifecycleState | None":
        # "submitted" was merged into "applied" (same meaning: CV sent). Records and
        # requests that still say "submitted" read as APPLIED.
        return cls.APPLIED if value == LEGACY_SUBMITTED else None


LEGACY_SUBMITTED = "submitted"


class ProgressStage(StrEnum):
    APPLIED = "applied"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFER = "offer"
    HIRED = "hired"
    WITHDRAWN = "withdrawn"


class InterviewType(StrEnum):
    PHONE = "phone"
    VIDEO = "video"
    ONSITE = "onsite"
    TECHNICAL = "technical"
    BEHAVIORAL = "behavioral"
    OTHER = "other"
