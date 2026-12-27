from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_service import get_dashboard_summary


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
)
def dashboard_summary_api(
    as_of_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    return get_dashboard_summary(
        db=db,
        as_of_date=as_of_date,
    )
