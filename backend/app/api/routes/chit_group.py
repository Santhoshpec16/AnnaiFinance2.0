from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.chit_group import (
    ChitAuctionComplete,
    ChitAuctionReschedule,
    ChitAuctionResponse,
    ChitGroupCreate,
    ChitGroupDetailResponse,
    ChitGroupSummaryResponse,
    ChitGroupUpdate,
    ChitParticipantAdd,
    ChitParticipantResponse,
)
from app.services.chit_group_service import (
    activate_chit_group,
    add_participant_to_group,
    complete_chit_auction,
    complete_chit_group,
    create_chit_group,
    get_chit_group_detail,
    list_chit_groups,
    list_group_participants,
    remove_participant_from_group,
    reschedule_chit_auction,
    update_chit_group,
)


router = APIRouter(
    prefix="/chit/groups",
    tags=["Chit Fund Groups"],
)


def _map_error(exc: ValueError) -> HTTPException:
    msg = str(exc)
    if "not found" in msg.lower():
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg)
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


@router.post(
    "",
    response_model=ChitGroupDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_group_api(
    data: ChitGroupCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return create_chit_group(db=db, data=data, created_by=current_owner.id)
    except ValueError as exc:
        raise _map_error(exc)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group could not be created due to a conflict.",
        )


@router.get("", response_model=list[ChitGroupSummaryResponse])
def list_groups_api(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return list_chit_groups(db=db, status_filter=status_filter)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{group_id}", response_model=ChitGroupDetailResponse)
def get_group_detail_api(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_chit_group_detail(db=db, group_id=group_id)
    except ValueError as exc:
        raise _map_error(exc)


@router.patch("/{group_id}", response_model=ChitGroupDetailResponse)
def update_group_api(
    group_id: UUID,
    data: ChitGroupUpdate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return update_chit_group(
            db=db,
            group_id=group_id,
            data=data,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group update conflicts with existing data.",
        )


@router.post("/{group_id}/activate", response_model=ChitGroupDetailResponse)
def activate_group_api(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return activate_chit_group(
            db=db,
            group_id=group_id,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.post("/{group_id}/complete", response_model=ChitGroupDetailResponse)
def complete_group_api(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return complete_chit_group(
            db=db,
            group_id=group_id,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.get(
    "/{group_id}/participants",
    response_model=list[ChitParticipantResponse],
)
def list_participants_api(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return list_group_participants(db=db, group_id=group_id)
    except ValueError as exc:
        raise _map_error(exc)


@router.post(
    "/{group_id}/participants",
    response_model=ChitParticipantResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_participant_api(
    group_id: UUID,
    data: ChitParticipantAdd,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return add_participant_to_group(
            db=db,
            group_id=group_id,
            data=data,
            created_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Customer is already a member of this group.",
        )


@router.delete(
    "/{group_id}/participants/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_participant_api(
    group_id: UUID,
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        remove_participant_from_group(
            db=db,
            group_id=group_id,
            customer_id=customer_id,
            modified_by=current_owner.id,
        )
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except ValueError as exc:
        raise _map_error(exc)


@router.patch(
    "/{group_id}/auctions/{cycle_number}/reschedule",
    response_model=ChitAuctionResponse,
)
def reschedule_auction_api(
    group_id: UUID,
    cycle_number: int,
    data: ChitAuctionReschedule,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return reschedule_chit_auction(
            db=db,
            group_id=group_id,
            cycle_number=cycle_number,
            data=data,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)


@router.post(
    "/{group_id}/auctions/{cycle_number}/complete",
    response_model=ChitAuctionResponse,
)
def complete_auction_api(
    group_id: UUID,
    cycle_number: int,
    data: ChitAuctionComplete,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return complete_chit_auction(
            db=db,
            group_id=group_id,
            cycle_number=cycle_number,
            data=data,
            modified_by=current_owner.id,
        )
    except ValueError as exc:
        raise _map_error(exc)
