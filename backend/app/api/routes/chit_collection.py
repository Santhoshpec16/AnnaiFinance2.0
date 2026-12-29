from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.chit_collection import (
    ChitAccountPeriodSummaryResponse,
    ChitCollectionCreate,
    ChitCollectionListResponse,
    ChitCollectionResponse,
    ChitDailyAttendanceResponse,
    ChitLeaveCreate,
    ChitLeaveDeleteResponse,
    ChitLeaveResponse,
    ChitPeriodAttendanceResponse,
    ChitPeriodSummaryResponse,
)
from app.services.chit_collection_service import (
    get_account_period_summary,
    get_daily_chit_attendance,
    get_period_chit_attendance,
    get_period_payment_summary,
    list_account_chit_collections,
    list_period_chit_collections,
    mark_chit_leave,
    record_chit_payment,
    remove_chit_leave,
)


router = APIRouter(
    prefix="/chit",
    tags=["Chit Fund Collections"],
)


def _map_error(exc: ValueError) -> HTTPException:
    msg = str(exc)
    if "not found" in msg.lower():
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg)
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


def _validate_history_filters(
    date_from: date | None,
    date_to: date | None,
    payment_method: str | None = None,
) -> str | None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from cannot be later than date_to.",
        )
    if payment_method is None:
        return None
    normalized = payment_method.strip().upper()
    if not normalized:
        return None
    if normalized not in ("CASH", "UPI"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment_method filter. Use CASH or UPI.",
        )
    return normalized


@router.post(
    "/collections",
    response_model=ChitCollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_chit_payment_api(
    data: ChitCollectionCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return record_chit_payment(
            db=db,
            data=data,
            created_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/accounts/{account_id}/collections",
    response_model=ChitCollectionListResponse,
)
def list_account_collections_api(
    account_id: UUID,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    _validate_history_filters(date_from, date_to)
    try:
        return list_account_chit_collections(
            db=db,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/groups/{group_id}/periods/{period_number}/collections",
    response_model=ChitCollectionListResponse,
)
def list_period_collections_api(
    group_id: UUID,
    period_number: int,
    payment_method: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    normalized_method = _validate_history_filters(date_from, date_to, payment_method)
    try:
        return list_period_chit_collections(
            db=db,
            group_id=group_id,
            period_number=period_number,
            payment_method=normalized_method,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/accounts/{account_id}/periods/{period_number}/summary",
    response_model=ChitAccountPeriodSummaryResponse,
)
def get_account_period_summary_api(
    account_id: UUID,
    period_number: int,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_account_period_summary(
            db=db,
            account_id=account_id,
            period_number=period_number,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.post(
    "/accounts/{account_id}/leave",
    response_model=ChitLeaveResponse,
    status_code=status.HTTP_201_CREATED,
)
def mark_chit_leave_api(
    account_id: UUID,
    data: ChitLeaveCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return mark_chit_leave(
            db=db,
            account_id=account_id,
            data=data,
            created_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.delete(
    "/accounts/{account_id}/leave",
    response_model=ChitLeaveDeleteResponse,
)
def remove_chit_leave_api(
    account_id: UUID,
    collection_date: date = Query(...),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return remove_chit_leave(
            db=db,
            account_id=account_id,
            collection_date=collection_date,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/groups/{group_id}/attendance",
    response_model=ChitDailyAttendanceResponse,
)
def get_daily_chit_attendance_api(
    group_id: UUID,
    attendance_date: date = Query(..., alias="date"),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_daily_chit_attendance(
            db=db,
            group_id=group_id,
            attendance_date=attendance_date,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/groups/{group_id}/periods/{period_number}/attendance",
    response_model=ChitPeriodAttendanceResponse,
)
def get_period_chit_attendance_api(
    group_id: UUID,
    period_number: int,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_period_chit_attendance(
            db=db,
            group_id=group_id,
            period_number=period_number,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/groups/{group_id}/periods/{period_number}/summary",
    response_model=ChitPeriodSummaryResponse,
)
def get_period_payment_summary_api(
    group_id: UUID,
    period_number: int,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_period_payment_summary(
            db=db,
            group_id=group_id,
            period_number=period_number,
        )
    except ValueError as exc:
        raise _map_error(exc)
