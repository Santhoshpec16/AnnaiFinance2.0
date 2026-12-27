from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LoanCycleCreate(BaseModel):
    principal_amount: Decimal = Field(
        ...,
        ge=Decimal("10000"),
        le=Decimal("9999999999.99"),
        multiple_of=Decimal("1000"),
        max_digits=12,
        decimal_places=2,
    )

    duration_days: int = Field(
        ...,
        strict=True,
        gt=0,
    )

    interest_rate: int = Field(
        ...,
        strict=True,
        ge=0,
        le=100,
    )

    disbursement_date: date

    disbursement_method: Literal["CASH", "UPI"] | None = None

    @model_validator(mode="after")
    def validate_loan_terms(self):
        if self.principal_amount % self.duration_days != 0:
            raise ValueError(
                "Principal must be exactly divisible by duration. "
                "Daily collection must be a whole-number amount."
            )

        upfront_interest = (
            self.principal_amount * self.interest_rate / 100
        )

        if upfront_interest > self.principal_amount:
            raise ValueError(
                "Upfront interest cannot exceed the principal amount."
            )

        return self

    @model_validator(mode="after")
    def validate_disbursement_date(self):
        if self.disbursement_date > date.today():
            raise ValueError(
                "Disbursement date cannot be in the future."
            )

        return self


class LoanCycleResponse(BaseModel):
    id: UUID
    account_id: UUID
    cycle_number: int

    reference_year: int | None = None
    reference_number: int | None = None

    principal_amount: Decimal
    duration_days: int
    interest_rate: int

    upfront_interest: Decimal
    net_handover_amount: Decimal
    daily_collection_amount: Decimal

    disbursement_date: date
    disbursement_method: str | None

    disbursement_method: Literal["CASH", "UPI"] | None
    status: Literal["ACTIVE", "CLOSED"]

    created_by: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class LoanCycleRenewalCreate(BaseModel):
    """
    Input required to create a subsequent LoanCycle.

    Principal, duration and interest rate are inherited
    from the previous LoanCycle.
    """

    disbursement_date: date

    disbursement_method: Literal["CASH", "UPI"] | None = None

# ==================================================
# ACCOUNT CLOSURE AND RENEWAL SCHEMAS
# ==================================================

class AccountClosureVerificationResponse(BaseModel):
    account_id: UUID
    account_number: int
    account_status: Literal["ACTIVE", "CLOSED"]

    loan_cycle_id: UUID
    cycle_number: int
    loan_cycle_status: Literal["ACTIVE", "CLOSED"]

    principal_amount: Decimal
    total_collected: Decimal
    outstanding_amount: Decimal

    duration_days: int
    interest_rate: int

    eligible_for_closure: bool
    available_actions: list[
        Literal["COMPLETELY_CLOSED", "RENEWED"]
    ]


class AccountClosureRequest(BaseModel):
    closure_type: Literal[
        "COMPLETELY_CLOSED",
        "RENEWED",
    ]

    notes: str | None = None

    renewal_data: LoanCycleRenewalCreate | None = None

    @model_validator(mode="after")
    def validate_closure_request(self):
        if (
            self.closure_type == "RENEWED"
            and self.renewal_data is None
        ):
            raise ValueError(
                "Renewal details are required."
            )

        if (
            self.closure_type == "COMPLETELY_CLOSED"
            and self.renewal_data is not None
        ):
            raise ValueError(
                "Renewal details must not be supplied "
                "for complete closure."
            )

        return self


class AccountClosureResponse(BaseModel):
    account_id: UUID
    account_status: Literal["ACTIVE", "CLOSED"]

    closure_type: Literal[
        "COMPLETELY_CLOSED",
        "RENEWED",
    ]

    previous_cycle_id: UUID
    new_cycle_id: UUID | None = None

    new_cycle_number: int | None = None

    reference_year: int | None = None
    reference_number: int | None = None

    principal_amount: Decimal | None = None
    duration_days: int | None = None
    interest_rate: int | None = None