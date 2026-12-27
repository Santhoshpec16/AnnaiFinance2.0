from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.reports import (
    ClosureLeaderboardResponse,
    DailyCollectionReportResponse,
    DailyLeaveReportResponse,
    LendingRegistryResponse,
    MonthlyAttendanceReportResponse,
    PaymentRecordsResponse,
)
from app.services.report_export_service import (
    XLSX_MEDIA_TYPE,
    build_daily_collection_excel,
    build_lending_registry_excel,
    build_monthly_attendance_excel,
)
from app.services.report_service import (
    get_closure_leaderboard,
    get_daily_collection_report,
    get_daily_leave_report,
    get_lending_registry_report,
    get_monthly_attendance_report,
    get_payment_records_report,
)


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


@router.get(
    "/daily-collection",
    response_model=DailyCollectionReportResponse,
)
def daily_collection_report_api(
    collection_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    return get_daily_collection_report(
        db=db,
        collection_date=collection_date,
    )


@router.get(
    "/closure-leaderboard",
    response_model=ClosureLeaderboardResponse,
)
def closure_leaderboard_api(
    search: str | None = Query(default=None),
    band: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_closure_leaderboard(
            db=db,
            search=search,
            band=band,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/daily-leaves",
    response_model=DailyLeaveReportResponse,
)
def daily_leaves_report_api(
    leave_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    return get_daily_leave_report(
        db=db,
        leave_date=leave_date,
    )


@router.get(
    "/lending-registry",
    response_model=LendingRegistryResponse,
)
def lending_registry_report_api(
    month: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_lending_registry_report(
            db=db,
            month=month,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/payment-records",
    response_model=PaymentRecordsResponse,
)
def payment_records_report_api(
    view: Literal["CUSTOMER", "ACCOUNT"] = Query(default="CUSTOMER"),
    period: Literal[
        "CURRENT_WEEK",
        "PREVIOUS_WEEK",
        "CURRENT_MONTH",
        "PREVIOUS_MONTH",
        "CUSTOM",
    ] = Query(default="CURRENT_WEEK"),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_payment_records_report(
            db=db,
            view=view,
            period=period,
            from_date=from_date,
            to_date=to_date,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/monthly-attendance",
    response_model=MonthlyAttendanceReportResponse,
)
def monthly_attendance_report_api(
    month: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_monthly_attendance_report(
            db=db,
            month=month,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/daily-collection/export")
def export_daily_collection_excel_api(
    collection_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    content, filename = build_daily_collection_excel(
        db=db,
        collection_date=collection_date,
    )
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get("/monthly-attendance/export")
def export_monthly_attendance_excel_api(
    month: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        content, filename = build_monthly_attendance_excel(
            db=db,
            month=month,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get("/lending-registry/export")
def export_lending_registry_excel_api(
    month: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        content, filename = build_lending_registry_excel(
            db=db,
            month=month,
            search=search,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
