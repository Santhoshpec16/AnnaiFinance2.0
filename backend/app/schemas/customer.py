from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


# Mobile number validation:
# 10–15 digits, with an optional leading +
MOBILE_PATTERN = r"^\+?[0-9]{10,15}$"


class CustomerCreate(BaseModel):
    full_name: str = Field(
        min_length=2,
        max_length=150
    )

    mobile_number: str = Field(
        pattern=MOBILE_PATTERN
    )

    alternate_mobile: str | None = Field(
        default=None,
        pattern=MOBILE_PATTERN
    )

    address: str | None = None

    area: str = Field(
        min_length=2,
        max_length=150
    )

    reference_person: str | None = Field(
        default=None,
        max_length=150
    )

    notes: str | None = None


class CustomerUpdate(BaseModel):
    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150
    )

    mobile_number: str | None = Field(
        default=None,
        pattern=MOBILE_PATTERN
    )

    alternate_mobile: str | None = Field(
        default=None,
        pattern=MOBILE_PATTERN
    )

    address: str | None = None

    area: str | None = Field(
        default=None,
        min_length=2,
        max_length=150
    )

    reference_person: str | None = Field(
        default=None,
        max_length=150
    )

    notes: str | None = None

    @model_validator(mode="after")
    def validate_update(self):
        # Reject requests with no fields.
        if not self.model_fields_set:
            raise ValueError(
                "At least one field must be provided."
            )

        # Required customer fields cannot be set to NULL.
        if "full_name" in self.model_fields_set:
            if self.full_name is None:
                raise ValueError(
                    "Customer name cannot be empty."
                )

        if "mobile_number" in self.model_fields_set:
            if self.mobile_number is None:
                raise ValueError(
                    "Mobile number cannot be empty."
                )

        if "area" in self.model_fields_set:
            if self.area is None:
                raise ValueError(
                    "Area cannot be empty."
                )

        return self


class CustomerStatusUpdate(BaseModel):
    status: str = Field(
        pattern=r"^(ACTIVE|INACTIVE|BLOCKED)$"
    )


class CustomerResponse(BaseModel):
    id: UUID
    full_name: str
    mobile_number: str
    alternate_mobile: str | None
    address: str | None
    area: str
    reference_person: str | None
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)