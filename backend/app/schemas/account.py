from datetime import datetime , date 
from typing import Literal
from uuid import UUID
from decimal import Decimal


from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.loan_cycle import LoanCycleCreate, LoanCycleResponse


class AccountCreate(BaseModel):
    customer_id: UUID

    assignment_method: Literal["AUTO", "MANUAL"] = "AUTO"

    account_number: int | None = Field(
        default=None,
        strict=True,
        gt=0,
    )

    notes: str | None = None

    # Initial loan cycle is mandatory for every new account.
    initial_loan: LoanCycleCreate

    @model_validator(mode="after")
    def validate_assignment(self):
        if self.assignment_method == "AUTO":
            if self.account_number is not None:
                raise ValueError(
                    "Account number must not be provided "
                    "when automatic assignment is selected."
                )

        elif self.assignment_method == "MANUAL":
            if self.account_number is None:
                raise ValueError(
                    "Account number is required for manual assignment."
                )

        return self


class AccountUpdate(BaseModel):
    notes: str | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError(
                "At least one field must be provided."
            )

        return self


class AccountResponse(BaseModel):
    id: UUID
    customer_id: UUID
    account_number: int
    status: Literal["ACTIVE", "CLOSED"]
    notes: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AccountCustomerSummary(BaseModel):
    """Customer information displayed inside Account Details."""

    id: UUID
    full_name: str
    mobile_number: str
    alternate_mobile: str | None
    area: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class AccountFinancialSummary(BaseModel):
    """Financial and repayment progress of the active LoanCycle."""

    principal_amount: Decimal
    daily_collection_amount: Decimal

    total_collected: Decimal
    outstanding_principal: Decimal

    duration_days: int
    actual_elapsed_days: int
    actual_remaining_days: int
    days_beyond_duration: int
    total_leave_days: int

    actual_completion_date: date | None
    actual_repayment_duration_days: int | None
    amount_wise_remaining_days: Decimal

    progress_difference_days: Decimal
    progress_status: Literal["AHEAD", "ON_TRACK", "BEHIND"]


class LoanCycleHistoricalSummary(BaseModel):
    """Correction-aware financial metrics for a LoanCycle in history."""

    principal_amount: Decimal
    daily_collection_amount: Decimal
    duration_days: int
    disbursement_date: date

    total_collected: Decimal
    outstanding_principal: Decimal

    actual_elapsed_days: int | None
    days_beyond_duration: int | None
    total_leave_days: int

    actual_completion_date: date | None
    actual_repayment_duration_days: int | None


class ClosureSummary(BaseModel):
    """Closure information associated with a LoanCycle."""

    closure_type: Literal["RENEWED", "COMPLETELY_CLOSED"]
    closure_date: date
    notes: str | None

    model_config = ConfigDict(from_attributes=True)


class LoanCycleHistoryItem(BaseModel):
    """A LoanCycle and its associated closure information."""

    loan_cycle: LoanCycleResponse
    closure: ClosureSummary | None = None
    financial_summary: LoanCycleHistoricalSummary | None = None


class AccountDetailsResponse(BaseModel):
    """Complete information required by the Account Details page."""

    account: AccountResponse
    customer: AccountCustomerSummary

    current_loan_cycle: LoanCycleResponse | None = None

    financial_summary: AccountFinancialSummary | None = None

    loan_cycle_history: list[LoanCycleHistoryItem] = Field(
        default_factory=list
    )