from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.db.database import get_db
from app.models.owner import Owner

from app.schemas.customer import (
    CustomerCreate,
    CustomerUpdate,
    CustomerStatusUpdate,
    CustomerResponse,
)

from app.services.customer_service import (
    create_customer,
    get_all_customers,
    get_customer_by_id,
    update_customer,
    update_customer_status,
)


router = APIRouter(
    prefix="/customers",
    tags=["Customer Management"]
)


# -----------------------------------------
# 1. Register a customer
# -----------------------------------------

@router.post(
    "",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED
)
def add_customer(
    customer_data: CustomerCreate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        customer = create_customer(
            db=db,
            customer_data=customer_data,
            modified_by=current_owner.id
        )

        return customer

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc)
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A customer with this mobile number already exists."
        )


# -----------------------------------------
# 2. List all customers
# -----------------------------------------

@router.get(
    "",
    response_model=list[CustomerResponse]
)
def list_customers(
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    return get_all_customers(db)


# -----------------------------------------
# 3. Get customer by ID
# -----------------------------------------

@router.get(
    "/{customer_id}",
    response_model=CustomerResponse
)
def get_customer(
    customer_id: UUID,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    customer = get_customer_by_id(
        db=db,
        customer_id=customer_id
    )

    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found."
        )

    return customer


# -----------------------------------------
# 4. Update customer details
# -----------------------------------------

@router.patch(
    "/{customer_id}",
    response_model=CustomerResponse
)
def edit_customer(
    customer_id: UUID,
    customer_data: CustomerUpdate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    try:
        customer = update_customer(
            db=db,
            customer_id=customer_id,
            customer_data=customer_data,
            modified_by=current_owner.id
        )

        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Customer not found."
            )

        return customer

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A customer with this mobile number already exists."
        )


# -----------------------------------------
# 5. Change customer status
# -----------------------------------------

@router.patch(
    "/{customer_id}/status",
    response_model=CustomerResponse
)
def change_customer_status(
    customer_id: UUID,
    status_data: CustomerStatusUpdate,
    db: Session = Depends(get_db),
    current_owner: Owner = Depends(get_current_owner)
):
    customer = update_customer_status(
        db=db,
        customer_id=customer_id,
        status_data=status_data,
        modified_by=current_owner.id
    )

    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found."
        )

    return customer