from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.reports import ClosureLeaderboardItem


class BusinessOverview(BaseModel):
    total_customers: int
    active_customers: int
    total_accounts: int
    active_accounts: int
    closed_accounts: int
    total_outstanding: Decimal


class TodaysOverview(BaseModel):
    today_collection: Decimal
    today_cash_collection: Decimal
    today_gpay_collection: Decimal
    today_loans_issued: Decimal
    today_leaves: int
    ready_for_closure: int


class RecentCollectionActivityItem(BaseModel):
    transaction_id: UUID
    customer_id: UUID
    customer_name: str
    account_id: UUID
    account_number: int
    amount: Decimal
    payment_method: Literal["CASH", "UPI"]
    recorded_at: datetime


class DashboardSummaryResponse(BaseModel):
    as_of_date: date
    business_overview: BusinessOverview
    todays_overview: TodaysOverview
    closure_preview: list[ClosureLeaderboardItem]
    recent_activity: list[RecentCollectionActivityItem]
