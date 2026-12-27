from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class CollectionPaymentCreate(BaseModel):
    loan_cycle_id: UUID

    amount: Decimal = Field(
        ...,
        gt=0,
        max_digits=12,
        decimal_places=2,
    )

    payment_method: Literal["CASH", "UPI"]


class CollectionBatchCreate(BaseModel):
    customer_id: UUID
    idempotency_key: UUID
    collection_date: date

    payments: list[CollectionPaymentCreate] = Field(
        ...,
        min_length=1,
    )
    confirm_leave_override: bool = False

    @model_validator(mode="after")
    def validate_collection_date(self):
        if self.collection_date > date.today():
            raise ValueError(
                "Collection date cannot be in the future."
            )

        return self


class CollectionTransactionResponse(BaseModel):
    id: UUID
    batch_id: UUID
    loan_cycle_id: UUID

    amount: Decimal
    payment_method: Literal["CASH", "UPI"]

    collection_date: date
    collected_at: datetime

    created_by: UUID
    updated_by: UUID | None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CollectionBatchResponse(BaseModel):
    id: UUID
    customer_id: UUID
    idempotency_key: UUID

    submitted_by: UUID
    submitted_at: datetime

    transactions: list[CollectionTransactionResponse]

    model_config = ConfigDict(from_attributes=True)


class CollectionCorrectionResponse(BaseModel):
    id: UUID

    original_transaction_id: UUID
    replacement_transaction_id: UUID

    reason: str
    corrected_by: UUID
    corrected_at: datetime

    model_config = ConfigDict(from_attributes=True)

class CustomerLeaveCreate(BaseModel):
    customer_id: UUID
    collection_date: date
    reason: str | None = Field(
        default=None,
        max_length=500,
    )

    @model_validator(mode="after")
    def validate_collection_date(self):
        if self.collection_date > date.today():
            raise ValueError(
                "Leave date cannot be in the future."
            )
        return self


class AccountLeaveCreate(BaseModel):
    account_id: UUID
    collection_date: date
    reason: str | None = Field(
        default=None,
        max_length=500,
    )

    @model_validator(mode="after")
    def validate_collection_date(self):
        if self.collection_date > date.today():
            raise ValueError(
                "Leave date cannot be in the future."
            )
        return self


class LeaveStatusItem(BaseModel):
    id: UUID
    loan_cycle_id: UUID
    collection_date: date
    status: Literal["LEAVE"]
    leave_reason: str | None


class LeaveResponse(BaseModel):
    customer_id: UUID | None = None
    account_id: UUID | None = None

    collection_date: date
    created_count: int
    skipped_count: int

    statuses: list[LeaveStatusItem]

class DailyCollectionAccountItem(BaseModel):
    account_id: UUID
    account_number: int

    loan_cycle_id: UUID
    cycle_number: int

    principal_amount: Decimal
    daily_collection_amount: Decimal
    duration_days: int
    disbursement_date: date

    total_collected: Decimal
    outstanding_principal: Decimal

    daily_status: Literal["COLLECTED", "LEAVE"] | None
    leave_reason: str | None

    collected_today: Decimal
    transactions_today: int


class DailyCollectionCustomerSummary(BaseModel):
    customer_id: UUID
    customer_name: str
    mobile_number: str
    area: str

    total_accounts: int
    matching_accounts: int
    collected_accounts: int
    leave_accounts: int

    total_collected_today: Decimal


class DailyCollectionListResponse(BaseModel):
    collection_date: date
    total_customers: int
    total_accounts: int

    customers: list[DailyCollectionCustomerSummary]


class CustomerDailyCollectionResponse(BaseModel):
    collection_date: date

    customer_id: UUID
    customer_name: str
    mobile_number: str
    area: str

    total_accounts: int
    collected_accounts: int
    leave_accounts: int

    total_collected_today: Decimal

    accounts: list[DailyCollectionAccountItem]

class CollectionCorrectionCreate(BaseModel):
    amount: Decimal = Field(
        ...,
        gt=0,
        max_digits=12,
        decimal_places=2,
    )

    payment_method: Literal["CASH", "UPI"]
    collection_date: date

    reason: str = Field(
        ...,
        min_length=3,
        max_length=1000,
    )

    confirm_leave_override: bool = False

    @model_validator(mode="after")
    def validate_collection_date(self):
        if self.collection_date > date.today():
            raise ValueError(
                "Collection date cannot be in the future."
            )

        if not self.reason.strip():
            raise ValueError(
                "Correction reason cannot be empty."
            )

        return self

class CollectionHistoryCorrectionDetail(BaseModel):
    correction_id: UUID
    original_transaction_id: UUID
    replacement_transaction_id: UUID
    reason: str
    corrected_by: UUID
    corrected_by_name: str
    corrected_at: datetime


class CollectionHistoryLeaveConversionDetail(BaseModel):
    conversion_id: UUID
    original_transaction_id: UUID
    daily_account_status_id: UUID | None = None
    reason: str
    leave_reason: str | None = None
    corrected_by: UUID
    corrected_by_name: str
    corrected_at: datetime


class CollectionHistoryBaseItem(BaseModel):
    activity_id: UUID
    activity_type: Literal["PAYMENT", "LEAVE"]

    collection_date: date
    recorded_at: datetime

    created_by: UUID
    created_by_name: str

    account_id: UUID
    account_number: int
    loan_cycle_id: UUID
    cycle_number: int


class CollectionHistoryPaymentItem(CollectionHistoryBaseItem):
    activity_type: Literal["PAYMENT"] = "PAYMENT"

    transaction_id: UUID

    amount: Decimal
    payment_method: Literal["CASH", "UPI"]
    collected_at: datetime

    updated_by: UUID | None
    updated_by_name: str | None

    batch_id: UUID
    batch_submitted_at: datetime
    batch_submitted_by: UUID
    batch_submitted_by_name: str

    correction_status: Literal["EFFECTIVE", "SUPERSEDED"]

    correction_as_original: CollectionHistoryCorrectionDetail | None
    correction_as_replacement: CollectionHistoryCorrectionDetail | None
    leave_conversion: CollectionHistoryLeaveConversionDetail | None = None


class CollectionHistoryLeaveItem(CollectionHistoryBaseItem):
    activity_type: Literal["LEAVE"] = "LEAVE"

    leave_reason: str | None = None
    status: Literal["LEAVE", "CORRECTED", "REMOVED"]


CollectionHistoryItem = Annotated[
    CollectionHistoryPaymentItem | CollectionHistoryLeaveItem,
    Field(discriminator="activity_type"),
]


class CollectionHistoryResponse(BaseModel):
    total_count: int
    limit: int
    offset: int
    items: list[CollectionHistoryItem]


class CustomerSubmissionLeaveAction(BaseModel):
    account_id: UUID
    reason: str | None = Field(
        default=None,
        max_length=500,
    )


class CustomerCollectionSubmissionCreate(BaseModel):
    customer_id: UUID
    idempotency_key: UUID
    collection_date: date

    payments: list[CollectionPaymentCreate] = Field(
        default_factory=list,
    )
    leave_actions: list[CustomerSubmissionLeaveAction] = Field(
        default_factory=list,
    )
    confirm_leave_override: bool = False

    @model_validator(mode="after")
    def validate_submission(self):
        if self.collection_date > date.today():
            raise ValueError(
                "Collection date cannot be in the future."
            )

        if not self.payments and not self.leave_actions:
            raise ValueError(
                "At least one payment or leave action is required."
            )

        return self


class CustomerSubmissionLeaveResult(BaseModel):
    created_count: int
    skipped_count: int
    statuses: list[LeaveStatusItem]


class CustomerCollectionSubmissionResponse(BaseModel):
    success: bool = True
    submission_type: Literal["PAYMENT_ONLY", "LEAVE_ONLY", "COMBINED"]
    batch_id: UUID | None = None
    customer_id: UUID
    idempotency_key: UUID
    collection_date: date

    submitted_by: UUID
    submitted_at: datetime

    total_payment_amount: Decimal
    transaction_count: int
    transactions: list[CollectionTransactionResponse]
    leave_actions: CustomerSubmissionLeaveResult


class PaymentToLeaveCreate(BaseModel):
    reason: str = Field(
        ...,
        min_length=3,
        max_length=1000,
    )
    leave_reason: str | None = Field(
        default=None,
        max_length=500,
    )

    @model_validator(mode="after")
    def validate_conversion_input(self):
        if not self.reason.strip():
            raise ValueError("Correction reason cannot be empty.")
        return self


class PaymentToLeaveResponse(BaseModel):
    conversion_id: UUID
    original_transaction_id: UUID
    daily_account_status_id: UUID
    collection_date: date
    account_id: UUID
    loan_cycle_id: UUID
    status: Literal["LEAVE"] = "LEAVE"
    reason: str
    leave_reason: str | None = None
    corrected_at: datetime
    corrected_by: UUID


class CompleteCustomerCollectionCreate(BaseModel):
    payment_method: Literal["CASH", "UPI"]
    collection_date: date | None = None
    idempotency_key: UUID


class CompleteCustomerCollectionTransactionItem(BaseModel):
    id: UUID
    account_id: UUID
    account_number: int
    loan_cycle_id: UUID
    amount: Decimal
    payment_method: Literal["CASH", "UPI"]


class CompleteCustomerCollectionResponse(BaseModel):
    batch_id: UUID
    customer_id: UUID
    customer_name: str
    idempotency_key: UUID
    payment_method: Literal["CASH", "UPI"]
    collection_date: date
    accounts_collected: int
    total_amount: Decimal
    submitted_by: UUID
    submitted_at: datetime
    transactions: list[CompleteCustomerCollectionTransactionItem]