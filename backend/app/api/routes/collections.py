from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uuid import UUID

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.collection import (
    CollectionBatchCreate,
    CollectionBatchResponse,
    CompleteCustomerCollectionCreate,
    CompleteCustomerCollectionResponse,
    CustomerCollectionSubmissionCreate,
    CustomerCollectionSubmissionResponse,
)
from app.services.collection_service import (
    complete_customer_collection,
    create_collection_batch,
    create_customer_submission,
)

from app.schemas.collection import (
    CustomerLeaveCreate,
    AccountLeaveCreate,
    LeaveResponse,
)

from app.services.leave_service import (
    mark_customer_leave,
    mark_account_leave,
)

from datetime import date

from app.schemas.collection import (
    DailyCollectionListResponse,
    CustomerDailyCollectionResponse,
)

from app.services.daily_collection_service import (
    get_daily_collection_list,
    get_customer_daily_collection,
)


from app.schemas.collection import (
    CollectionCorrectionCreate,
    CollectionCorrectionResponse,
    PaymentToLeaveCreate,
    PaymentToLeaveResponse,
)
from app.services.collection_correction_service import (
    convert_payment_to_leave,
    correct_collection_transaction,
)

from typing import Literal
from fastapi import Query

from app.schemas.collection import CollectionHistoryResponse

from app.services.collection_history_service import (
    get_account_collection_history,
    get_customer_collection_history,
)


router = APIRouter(
    prefix="/collections",
    tags=["Collection Management"]
)


@router.post(
    "",
    response_model=CollectionBatchResponse,
    status_code=status.HTTP_201_CREATED
)
def add_collection_batch(
    batch_data: CollectionBatchCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        return create_collection_batch(
            db=db,
            batch_data=batch_data,
            submitted_by=current_owner.id
        )

    except ValueError as exc:
        message = str(exc)

        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Customer not found."
            else status.HTTP_409_CONFLICT
        )

        raise HTTPException(
            status_code=error_status,
            detail=message
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Collection could not be recorded due to a data conflict."
        )


@router.post(
    "/customer-submission",
    response_model=CustomerCollectionSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_customer_collections(
    submission_data: CustomerCollectionSubmissionCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return create_customer_submission(
            db=db,
            submission_data=submission_data,
            submitted_by=current_owner.id,
        )

    except ValueError as exc:
        message = str(exc)

        error_status = (
            status.HTTP_404_NOT_FOUND
            if message in (
                "Customer not found.",
                "Account not found.",
            )
            else status.HTTP_409_CONFLICT
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Customer submission could not be recorded due to a data conflict.",
        )

@router.post(
    "/leave/customer",
    response_model=LeaveResponse,
    status_code=status.HTTP_200_OK,
)
def mark_customer_leave_api(
    leave_data: CustomerLeaveCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return mark_customer_leave(
            db=db,
            customer_id=leave_data.customer_id,
            collection_date=leave_data.collection_date,
            marked_by=current_owner.id,
            reason=leave_data.reason,
        )

    except ValueError as exc:
        message = str(exc)

        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Customer not found."
            else status.HTTP_409_CONFLICT
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Leave could not be marked due to a data conflict.",
        )

@router.post(
    "/leave/account",
    response_model=LeaveResponse,
    status_code=status.HTTP_200_OK,
)
def mark_account_leave_api(
    leave_data: AccountLeaveCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return mark_account_leave(
            db=db,
            account_id=leave_data.account_id,
            collection_date=leave_data.collection_date,
            marked_by=current_owner.id,
            reason=leave_data.reason,
        )

    except ValueError as exc:
        message = str(exc)

        error_status = (
            status.HTTP_404_NOT_FOUND
            if message in (
                "Account not found.",
                "Customer not found.",
            )
            else status.HTTP_409_CONFLICT
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Leave could not be marked due to a data conflict.",
        )

@router.get(
    "/daily",
    response_model=DailyCollectionListResponse,
)
def get_daily_collection_list_api(
    collection_date: date,
    status_filter: str = "ALL",
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_daily_collection_list(
            db=db,
            collection_date=collection_date,
            status_filter=status_filter,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

@router.get(
    "/daily/customers/{customer_id}",
    response_model=CustomerDailyCollectionResponse,
)
def get_customer_daily_collection_api(
    customer_id: UUID,
    collection_date: date,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_customer_daily_collection(
            db=db,
            customer_id=customer_id,
            collection_date=collection_date,
        )

    except ValueError as exc:
        message = str(exc)

        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Customer not found."
            else status.HTTP_400_BAD_REQUEST
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

@router.post(
    "/transactions/{transaction_id}/correction",
    response_model=CollectionCorrectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def correct_collection(
    transaction_id: UUID,
    correction_data: CollectionCorrectionCreate,
    db: Session = Depends(get_db),
    current_owner=Depends(get_current_owner),
):
    try:
        correction = correct_collection_transaction(
            db=db,
            transaction_id=transaction_id,
            correction_data=correction_data,
            corrected_by=current_owner.id,
        )

        return correction

    except ValueError as exc:
        message = str(exc)

        if "not found" in message.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=message,
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=message,
        )

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Collection correction conflicts with existing records.",
        )


@router.post(
    "/transactions/{transaction_id}/convert-to-leave",
    response_model=PaymentToLeaveResponse,
    status_code=status.HTTP_201_CREATED,
)
def convert_payment_to_leave_api(
    transaction_id: UUID,
    conversion_data: PaymentToLeaveCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return convert_payment_to_leave(
            db=db,
            transaction_id=transaction_id,
            conversion_data=conversion_data,
            corrected_by=current_owner.id,
        )

    except ValueError as exc:
        message = str(exc)

        if "not found" in message.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=message,
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=message,
        )

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payment to Leave conversion conflicts with existing records.",
        )

@router.get(
    "/accounts/{account_id}/history",
    response_model=CollectionHistoryResponse,
)
def get_account_collection_history_api(
    account_id: UUID,
    from_date: date | None = None,
    to_date: date | None = None,
    payment_method: Literal["CASH", "UPI"] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_account_collection_history(
            db=db,
            account_id=account_id,
            from_date=from_date,
            to_date=to_date,
            payment_method=payment_method,
            limit=limit,
            offset=offset,
        )

    except ValueError as exc:
        message = str(exc)
        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Account not found."
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=error_status,
            detail=message,
        )


@router.get(
    "/customers/{customer_id}/history",
    response_model=CollectionHistoryResponse,
)
def get_customer_collection_history_api(
    customer_id: UUID,
    from_date: date | None = None,
    to_date: date | None = None,
    payment_method: Literal["CASH", "UPI"] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return get_customer_collection_history(
            db=db,
            customer_id=customer_id,
            from_date=from_date,
            to_date=to_date,
            payment_method=payment_method,
            limit=limit,
            offset=offset,
        )

    except ValueError as exc:
        message = str(exc)
        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Customer not found."
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=error_status,
            detail=message,
        )


@router.post(
    "/customers/{customer_id}/complete-collection",
    response_model=CompleteCustomerCollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def complete_customer_collection_api(
    customer_id: UUID,
    request_data: CompleteCustomerCollectionCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return complete_customer_collection(
            db=db,
            customer_id=customer_id,
            request_data=request_data,
            submitted_by=current_owner.id,
        )

    except ValueError as exc:
        message = str(exc)
        error_status = (
            status.HTTP_404_NOT_FOUND
            if message == "Customer not found."
            else status.HTTP_409_CONFLICT
        )
        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete customer collection could not be recorded due to a data conflict.",
        )