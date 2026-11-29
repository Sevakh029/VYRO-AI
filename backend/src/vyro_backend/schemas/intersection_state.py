from pydantic import AliasChoices, Field

from .base import UTCDateTime, VYROSchema


class IntersectionState(VYROSchema):
    intersection_id: str = Field(
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("intersection_id", "signal_id"),
        serialization_alias="signal_id",
    )
    phase_id: int = Field(
        ge=0,
        validation_alias=AliasChoices("phase_id", "phase"),
        serialization_alias="phase",
    )
    time_in_phase_s: float = Field(ge=0, allow_inf_nan=False)
    detector_counts: dict[str, int] = Field(default_factory=dict)
    timestamp: UTCDateTime = Field(
        validation_alias=AliasChoices("timestamp", "ts_utc"),
        serialization_alias="ts_utc",
    )
    schema_version: str = Field(default="0.2", min_length=1, max_length=32)
