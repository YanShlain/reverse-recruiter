from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

WorkType = Literal["on-site", "hybrid"]


class SearchFilters(BaseModel):
    """Validated search filters shared by the API and saved searches.

    Omitted field -> default; explicit null -> no restriction (except max_pages).
    """

    model_config = ConfigDict(extra="ignore")

    # No length cap: real LinkedIn boolean queries run well past 200 characters.
    keywords: Annotated[str, Field(min_length=1)]
    location: str | None = None
    max_days_old: Annotated[int, Field(ge=1, le=365)] | None = 7
    min_match_score: Annotated[float, Field(ge=0, le=100)] | None = 60
    work_type: list[WorkType] = ["on-site", "hybrid"]
    max_pages: Annotated[int, Field(ge=1, le=5)] = 1

    @field_validator("work_type", mode="before")
    @classmethod
    def _null_means_unrestricted(cls, v: object) -> object:
        return [] if v is None else v

    @field_validator("work_type")
    @classmethod
    def _dedupe(cls, v: list[WorkType]) -> list[WorkType]:
        return list(dict.fromkeys(v))
