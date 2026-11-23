from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LabConfig(StrictModel):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    timezone: str = "Asia/Kolkata"
    accent: str = Field(default="#087f8c", pattern=r"^#[0-9a-fA-F]{6}$")
    max_duration_hours: int = Field(default=24, ge=1, le=720)
    overnight_requires_faculty: bool = True
    outdoor_requires_weather_confirmation: bool = True
    categories: list[str] = Field(min_length=1, max_length=30)
    training_required: dict[str, str] = Field(default_factory=dict)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Use an IANA timezone such as Asia/Kolkata") from exc
        return value


class ItemNeed(StrictModel):
    category: str = Field(min_length=1, max_length=60)
    quantity: int = Field(default=1, ge=1, le=10)


class BorrowInput(StrictModel):
    message: str = Field(min_length=3, max_length=2000)
    starts_at: datetime
    ends_at: datetime
    items: list[ItemNeed] = Field(default_factory=list, max_length=10)
    environment: Literal["indoor", "outdoor", "unknown"] = "unknown"
    weather: Literal["dry_sheltered", "wet", "unknown"] = "unknown"
    phantom_power: Literal["available", "unavailable", "unknown"] = "unknown"
    faculty_approved: bool = False
    training: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def aware_dates(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Include a timezone offset in request dates")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def valid_range(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("End must follow start")
        if (self.ends_at - self.starts_at).total_seconds() > 31 * 86400:
            raise ValueError("Request cannot exceed 31 days")
        return self


class Clarification(StrictModel):
    code: str
    message: str
    source_id: str | None = None


class LoginInput(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class DecisionInput(StrictModel):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=1000)


class AssetStatusInput(StrictModel):
    status: Literal["available", "under_maintenance", "retired"]


class MemberInput(StrictModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(default="", max_length=200)
    lab_id: str
    role: Literal["student", "manager"] = "student"
