from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.chit_group import (
    ChitAccountDetailResponse,
    ChitAccountNotesUpdate,
)
from app.services.chit_group_service import (
    get_chit_account_detail,
    update_chit_account_notes,
)


router = APIRouter(
    prefix="/chit/accounts",
    tags=["Chit Fund Accounts"],
)


def _map_error(exc: ValueError) -> HTTPException:
    msg = str(exc)
    if "not found" in msg.lower():
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg)
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


@router.get("/{account_id}", response_model=ChitAccountDetailResponse)
def get_chit_account_api(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_chit_account_detail(db=db, account_id=account_id)
    except ValueError as exc:
        raise _map_error(exc)


@router.patch("/{account_id}/notes", response_model=ChitAccountDetailResponse)
def update_chit_account_notes_api(
    account_id: UUID,
    data: ChitAccountNotesUpdate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return update_chit_account_notes(
            db=db,
            account_id=account_id,
            data=data,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)
