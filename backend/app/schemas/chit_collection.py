from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


ChitPaymentMethod = Literal["CASH", "UPI"]
ZERO_AMOUNT = Decimal("0.00")
MAX_CHIT_AMOUNT = Decimal("9999999999.99")  # Numeric(12, 2)


def _validate_strict_amount(value) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Amount must be a valid monetary number.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Amount must be a valid monetary number.")
    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")
    if dec <= ZERO_AMOUNT:
        raise ValueError("Amount must be strictly greater than zero.")
    if dec.as_tuple().exponent < -2:
        raise ValueError("Amount cannot have more than 2 decimal places.")
    if dec > MAX_CHIT_AMOUNT:
        raise ValueError("Amount exceeds maximum supported limit (9999999999.99).")
    return dec.quantize(Decimal("0.01"))


class ChitCollectionCreate(BaseModel):
    chit_account_id: UUID
    collection_date: date
    amount: Decimal
    payment_method: ChitPaymentMethod
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: UUID

    @field_validator("amount", mode="before")
    @classmethod
    def check_amount(cls, v):
        return _validate_strict_amount(v)

    @model_validator(mode="after")
    def normalize_notes(self):
        if self.notes is not None:
            stripped = self.notes.strip()
            self.notes = stripped if stripped else None
        return self


class ChitCollectionResponse(BaseModel):
    id: UUID
    chit_account_id: UUID
    chit_group_id: UUID
    chit_period_id: UUID
    customer_name: str
    group_code: str
    display_name: str
    period_number: int
    collection_date: date
    collected_at: datetime
    amount: Decimal
    payment_method: ChitPaymentMethod
    notes: str | None = None
    idempotency_key: UUID
    replayed: bool = False


class ChitCollectionListResponse(BaseModel):
    items: list[ChitCollectionResponse]
    total: int
    limit: int
    offset: int


class ChitAccountPeriodSummaryResponse(BaseModel):
    chit_account_id: UUID
    customer_id: UUID
    customer_name: str
    group_code: str
    group_name: str
    display_name: str
    period_number: int
    start_date: date
    end_date: date
    total_collected: Decimal
    transaction_count: int
    cash_total: Decimal
    upi_total: Decimal
    first_payment_date: date | None = None
    latest_payment_date: date | None = None
    payment_dates: list[date] = Field(default_factory=list)
    leave_dates: list[date] = Field(default_factory=list)


# --------------------------------------------------
# Stage 4B — Leave, Daily & Period Attendance, Summaries
# --------------------------------------------------

ChitAttendanceStatus = Literal["PAID", "LEAVE", "NO_PAYMENT"]


class ChitLeaveCreate(BaseModel):
    collection_date: date
    leave_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def normalize_reason(self):
        if self.leave_reason is not None:
            stripped = self.leave_reason.strip()
            self.leave_reason = stripped if stripped else None
        return self


class ChitLeaveResponse(BaseModel):
    id: UUID
    chit_account_id: UUID
    chit_group_id: UUID
    chit_period_id: UUID
    period_number: int
    collection_date: date
    status: Literal["LEAVE"] = "LEAVE"
    leave_reason: str | None = None
    created_at: datetime


class ChitLeaveDeleteResponse(BaseModel):
    deleted: bool = True
    chit_account_id: UUID
    period_number: int
    collection_date: date


class ChitDailyAttendanceRow(BaseModel):
    chit_account_id: UUID
    customer_id: UUID
    customer_name: str
    group_code: str
    display_name: str
    status: ChitAttendanceStatus
    total_paid: Decimal
    cash_amount: Decimal
    upi_amount: Decimal
    transaction_count: int
    leave_reason: str | None = None
    has_conflict: bool = False


class ChitDailyAttendanceResponse(BaseModel):
    chit_group_id: UUID
    group_code: str
    group_name: str
    period_number: int | None = None
    date: date
    total_collected: Decimal
    cash_total: Decimal
    upi_total: Decimal
    transaction_count: int
    items: list[ChitDailyAttendanceRow]


class ChitAttendanceCell(BaseModel):
    date: date
    status: ChitAttendanceStatus
    total_paid: Decimal
    cash_amount: Decimal
    upi_amount: Decimal
    transaction_count: int
    leave_reason: str | None = None
    has_conflict: bool = False


class ChitPeriodAttendanceRow(BaseModel):
    chit_account_id: UUID
    customer_id: UUID
    customer_name: str
    group_code: str
    display_name: str
    period_total: Decimal
    cash_total: Decimal
    upi_total: Decimal
    transaction_count: int
    days: list[ChitAttendanceCell]


class ChitPeriodAttendanceResponse(BaseModel):
    chit_group_id: UUID
    group_code: str
    group_name: str
    period_number: int
    start_date: date
    end_date: date
    period_status: Literal["ACTIVE", "CLOSED"]
    dates: list[date]
    total_collected: Decimal
    cash_total: Decimal
    upi_total: Decimal
    transaction_count: int
    items: list[ChitPeriodAttendanceRow]


class ChitPeriodAccountTotal(BaseModel):
    chit_account_id: UUID
    customer_id: UUID
    customer_name: str
    group_code: str
    display_name: str
    total_collected: Decimal
    cash_total: Decimal
    upi_total: Decimal
    transaction_count: int


class ChitPeriodSummaryResponse(BaseModel):
    chit_group_id: UUID
    group_code: str
    group_name: str
    period_number: int
    start_date: date
    end_date: date
    period_status: Literal["ACTIVE", "CLOSED"]
    total_collected: Decimal
    cash_total: Decimal
    upi_total: Decimal
    transaction_count: int
    paying_account_count: int
    accounts: list[ChitPeriodAccountTotal]
