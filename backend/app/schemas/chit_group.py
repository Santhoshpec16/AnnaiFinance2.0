from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


ChitGroupStatus = Literal["DRAFT", "ACTIVE", "COMPLETED"]
ChitAccountStatus = Literal["ACTIVE", "CLOSED"]
ChitAuctionStatus = Literal["SCHEDULED", "COMPLETED"]
ChitPeriodStatus = Literal["ACTIVE", "CLOSED"]


class ChitGroupCreate(BaseModel):
    group_code: str = Field(..., min_length=1, max_length=30)
    group_name: str = Field(..., min_length=1, max_length=150)
    first_auction_date: date
    duration_months: int = Field(default=10, strict=True, ge=1, le=120)

    @model_validator(mode="after")
    def strip_strings(self):
        self.group_code = self.group_code.strip().upper()
        self.group_name = self.group_name.strip()
        if not self.group_code:
            raise ValueError("Group code cannot be empty.")
        if not self.group_name:
            raise ValueError("Group name cannot be empty.")
        return self


class ChitGroupUpdate(BaseModel):
    group_name: str | None = Field(default=None, min_length=1, max_length=150)
    group_code: str | None = Field(default=None, min_length=1, max_length=30)

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if self.group_code is not None:
            self.group_code = self.group_code.strip().upper()
            if not self.group_code:
                raise ValueError("Group code cannot be empty.")
        if self.group_name is not None:
            self.group_name = self.group_name.strip()
            if not self.group_name:
                raise ValueError("Group name cannot be empty.")
        return self


class ChitParticipantAdd(BaseModel):
    customer_id: UUID
    notes: str | None = Field(default=None, max_length=1000)


class ChitAuctionReschedule(BaseModel):
    scheduled_auction_date: date


class ChitAuctionComplete(BaseModel):
    actual_auction_date: date


class ChitAuctionResponse(BaseModel):
    id: UUID
    chit_group_id: UUID
    cycle_number: int
    scheduled_auction_date: date
    actual_auction_date: date | None = None
    status: ChitAuctionStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChitPeriodResponse(BaseModel):
    id: UUID
    chit_group_id: UUID
    period_number: int
    start_date: date
    end_date: date
    status: ChitPeriodStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChitParticipantResponse(BaseModel):
    id: UUID
    customer_id: UUID
    customer_name: str
    mobile_number: str
    chit_group_id: UUID
    group_code: str
    group_name: str
    display_name: str
    status: ChitAccountStatus
    notes: str | None = None
    created_at: datetime


class ChitAccountDetailResponse(BaseModel):
    id: UUID
    customer_id: UUID
    customer_name: str
    mobile_number: str
    chit_group_id: UUID
    group_code: str
    group_name: str
    display_name: str
    status: ChitAccountStatus
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ChitAccountNotesUpdate(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def normalize_notes(self):
        if self.notes is not None:
            stripped = self.notes.strip()
            self.notes = stripped if stripped else None
        return self


class ChitGroupSummaryResponse(BaseModel):
    id: UUID
    group_code: str
    group_name: str
    first_auction_date: date
    duration_months: int
    status: ChitGroupStatus
    participant_count: int = 0
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class ChitGroupDetailResponse(BaseModel):
    id: UUID
    group_code: str
    group_name: str
    first_auction_date: date
    duration_months: int
    status: ChitGroupStatus
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    participants: list[ChitParticipantResponse] = Field(default_factory=list)
    auctions: list[ChitAuctionResponse] = Field(default_factory=list)
    periods: list[ChitPeriodResponse] = Field(default_factory=list)
