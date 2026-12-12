from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner

from app.schemas.account import (
    AccountCreate,
    AccountUpdate,
    AccountResponse,
    AccountDetailsResponse,
)

from app.services.account_service import (
    create_account,
    get_all_accounts,
    get_customer_accounts,
    get_account_details,
    update_account,
)
from app.schemas.loan_cycle import (
    AccountClosureVerificationResponse,
    AccountClosureRequest,
    AccountClosureResponse,
)

from app.services.loan_cycle_service import (
    verify_account_closure,
    process_account_closure,
)

router = APIRouter(
    prefix="/accounts",
    tags=["Account Management"]
)


# -----------------------------------------
# 1. Create account
# -----------------------------------------

@router.post(
    "",
    response_model=AccountResponse,
    status_code=status.HTTP_201_CREATED
)
def add_account(
    account_data: AccountCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        return create_account(
            db=db,
            account_data=account_data,
            modified_by=current_owner.id
        )

    except ValueError as exc:
        error_message = str(exc)

        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
                if error_message == "Customer not found."
                else status.HTTP_409_CONFLICT
            ),
            detail=error_message
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account number already exists for this customer."
        )


# -----------------------------------------
# 2. List all accounts
# -----------------------------------------

@router.get(
    "",
    response_model=list[AccountResponse]
)
def list_accounts(
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    return get_all_accounts(db)


# -----------------------------------------
# 3. Get customer accounts
# -----------------------------------------

@router.get(
    "/customer/{customer_id}",
    response_model=list[AccountResponse]
)
def list_customer_accounts(
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        return get_customer_accounts(
            db=db,
            customer_id=customer_id
        )

    except ValueError as exc:
        error_message = str(exc)

        if error_message == "Customer not found.":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=error_message
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=error_message
        )

# -----------------------------------------
# 4. Get complete account details by ID
# -----------------------------------------

@router.get(
    "/{account_id}",
    response_model=AccountDetailsResponse
)
def get_account(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    account_details = get_account_details(
        db=db,
        account_id=account_id
    )

    if account_details is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found."
        )

    return account_details


# -----------------------------------------
# 5. Update account notes
# -----------------------------------------

@router.patch(
    "/{account_id}",
    response_model=AccountResponse
)
def edit_account(
    account_id: UUID,
    account_data: AccountUpdate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    account = update_account(
        db=db,
        account_id=account_id,
        account_data=account_data,
        modified_by=current_owner.id
    )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found."
        )

    return account

# -----------------------------------------
# 6. Verify account closure eligibility
# -----------------------------------------

@router.get(
    "/{account_id}/closure-verification",
    response_model=AccountClosureVerificationResponse,
)
def check_account_closure(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return verify_account_closure(
            db=db,
            account_id=account_id,
        )

    except ValueError as exc:
        error_message = str(exc)

        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
                if error_message == "Account not found."
                else status.HTTP_409_CONFLICT
            ),
            detail=error_message,
        )

# -----------------------------------------
# 7. Process account closure or renewal
# -----------------------------------------

@router.post(
    "/{account_id}/closure",
    response_model=AccountClosureResponse,
)
def close_or_renew_account(
    account_id: UUID,
    closure_data: AccountClosureRequest,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner),
):
    try:
        return process_account_closure(
            db=db,
            account_id=account_id,
            closure_type=closure_data.closure_type,
            modified_by=current_owner.id,
            notes=closure_data.notes,
            renewal_data=closure_data.renewal_data,
        )

    except ValueError as exc:
        error_message = str(exc)

        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
                if error_message == "Account not found."
                else status.HTTP_409_CONFLICT
            ),
            detail=error_message,
        )