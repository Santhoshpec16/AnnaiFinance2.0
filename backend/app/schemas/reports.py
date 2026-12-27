from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

ClosureBand = Literal["READY_FOR_CLOSURE", "RED", "YELLOW", "GREEN", "GREY"]


# --------------------------------------------------
# Report 1 — Daily Collection Report
# --------------------------------------------------


class DailyCollectionEventItem(BaseModel):
    event_id: UUID
    customer_id: UUID
    customer_name: str
    recorded_at: datetime
    cash_amount: Decimal
    gpay_amount: Decimal
    total_amount: Decimal
    account_count: int


class DailyCollectionReportResponse(BaseModel):
    collection_date: date
    total_cash: Decimal
    total_gpay: Decimal
    grand_total: Decimal
    event_count: int
    items: list[DailyCollectionEventItem]


# --------------------------------------------------
# Report 2 — Accounts Leading to Closure
# --------------------------------------------------


class ClosureLeaderboardItem(BaseModel):
    account_id: UUID
    account_number: int
    customer_id: UUID
    customer_name: str
    mobile_number: str
    original_principal: Decimal
    total_collected: Decimal
    outstanding_balance: Decimal
    daily_collection_amount: Decimal
    disbursement_date: date
    remaining_financial_days: int
    closure_indicator: ClosureBand
    ready_for_closure: bool


class ClosureLeaderboardResponse(BaseModel):
    total_accounts: int
    ready_for_closure_count: int
    items: list[ClosureLeaderboardItem]


# --------------------------------------------------
# Report 3 — Daily Customer Leave List
# --------------------------------------------------


class DailyLeaveItem(BaseModel):
    leave_type: Literal["FULL_CUSTOMER_LEAVE", "ACCOUNT_LEAVE"]
    customer_id: UUID
    customer_name: str
    account_id: UUID | None = None
    account_number: int | None = None
    affected_accounts_count: int
    leave_date: date
    leave_reason: str | None = None


class DailyLeaveReportResponse(BaseModel):
    leave_date: date
    total_entries: int
    total_leave_accounts: int
    items: list[DailyLeaveItem]


# --------------------------------------------------
# Report 4 — Monthly Loan Lending Registry
# --------------------------------------------------


class LendingRegistryItem(BaseModel):
    disbursement_date: date
    customer_id: UUID
    customer_name: str
    account_id: UUID
    account_number: int
    principal_amount: Decimal
    interest_rate: int
    upfront_interest: Decimal
    net_handover_amount: Decimal
    duration_days: int
    reference_year: int | None = None
    reference_number: int | None = None
    formatted_reference_number: str | None = None


class LendingRegistryResponse(BaseModel):
    month: str
    period_start: date
    period_end: date
    total_loans: int
    total_principal: Decimal
    total_upfront_interest: Decimal
    total_net_handover: Decimal
    items: list[LendingRegistryItem]


# --------------------------------------------------
# Report 5 — Weekly & Monthly Customer Payment Records
# --------------------------------------------------


class PaymentRecordItem(BaseModel):
    customer_id: UUID
    customer_name: str
    account_id: UUID | None = None
    account_number: int | None = None
    collection_date: date
    total_payment: Decimal


class PaymentRecordsResponse(BaseModel):
    view: Literal["CUSTOMER", "ACCOUNT"]
    period: Literal[
        "CURRENT_WEEK",
        "PREVIOUS_WEEK",
        "CURRENT_MONTH",
        "PREVIOUS_MONTH",
        "CUSTOM",
    ]
    period_start: date
    period_end: date
    total_collection: Decimal
    record_count: int
    items: list[PaymentRecordItem]


# --------------------------------------------------
# Report 6 — Monthly Account Payment Attendance
# --------------------------------------------------


class MonthlyAttendanceRow(BaseModel):
    account_id: UUID
    account_number: int
    customer_id: UUID
    customer_name: str
    account_status: Literal["ACTIVE", "CLOSED"]
    daily_values: dict[int, Decimal | Literal["-"] | None]
    row_total: Decimal


class MonthlyAttendanceReportResponse(BaseModel):
    month: str
    year: int
    month_number: int
    days_in_month: int
    day_columns: list[int]
    account_count: int
    grand_total: Decimal
    rows: list[MonthlyAttendanceRow]
