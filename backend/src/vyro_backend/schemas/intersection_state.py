from typing import Annotated

from pydantic import AliasChoices, Field, StrictInt, field_validator

from .base import UTCDateTime, VYROSchema

Count = Annotated[StrictInt, Field(ge=0)]


class IntersectionState(VYROSchema):
    intersection_id: str = Field(
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("intersection_id", "signal_id"),
        serialization_alias="signal_id",
    )
    phase_id: StrictInt = Field(
        ge=0,
        validation_alias=AliasChoices("phase_id", "phase"),
        serialization_alias="phase",
    )
    time_in_phase_s: float = Field(ge=0, allow_inf_nan=False, strict=True)
    detector_counts: dict[str, Count] = Field(default_factory=dict)
    timestamp: UTCDateTime = Field(
        validation_alias=AliasChoices("timestamp", "ts_utc"),
        serialization_alias="ts_utc",
    )
    schema_version: str = Field(default="0.2", min_length=1, max_length=32)
    lane_queue_counts: dict[str, Count] | None = None

    @field_validator("detector_counts", "lane_queue_counts", mode="before")
    @classmethod
    def check_keys(cls, value):
        if isinstance(value, dict):
            for key in value:
                if not isinstance(key, str) or not key or key.strip() != key:
                    raise ValueError("Detector and lane IDs must be nonempty and unpadded")
        return value
