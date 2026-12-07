from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.owner import (
    OwnerResponse,
    OwnerSetupRequest,
    OwnerStatusUpdateRequest
)
from app.services.owner_service import (
    create_additional_owner,
    get_all_owners,
    update_owner_status
)


router = APIRouter(
    prefix="/owners",
    tags=["Owner Management"]
)


@router.post(
    "",
    response_model=OwnerResponse,
    status_code=status.HTTP_201_CREATED
)
def add_owner(
    owner_data: OwnerSetupRequest,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        owner = create_additional_owner(db, owner_data)
        return owner

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc)
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists."
        )


@router.get(
    "",
    response_model=list[OwnerResponse]
)
def list_owners(
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    return get_all_owners(db)


@router.patch(
    "/{owner_id}/status",
    response_model=OwnerResponse
)
def change_owner_status(
    owner_id: UUID,
    status_data: OwnerStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    if owner_id == current_owner.id and not status_data.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot deactivate your own account."
        )
    try:
        owner = update_owner_status(
            db=db,
            owner_id=owner_id,
            is_active=status_data.is_active
        )

        return owner

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND
            if str(exc) == "Owner not found."
            else status.HTTP_409_CONFLICT,
            detail=str(exc)
        )