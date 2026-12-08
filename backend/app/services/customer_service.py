from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate, CustomerStatusUpdate
from app.services.audit_service import add_audit_log


def create_customer(
    db: Session,
    customer_data: CustomerCreate,
    modified_by: UUID,
) -> Customer:

    try:
        # Check whether the mobile number already exists.
        existing_customer = db.scalar(
            select(Customer).where(
                Customer.mobile_number == customer_data.mobile_number
            )
        )

        if existing_customer:
            raise ValueError("A customer with this mobile number already exists.")

        # Create the customer.
        customer = Customer(**customer_data.model_dump())

        db.add(customer)
        db.flush()

        # Record the creation in the audit log.
        add_audit_log(
            db,
            record_type="CUSTOMER",
            record_id=customer.id,
            action="CREATE",
            modified_by=modified_by,
            new_values=customer_data.model_dump(),
        )

        db.commit()
        db.refresh(customer)

        return customer

    except Exception:
        db.rollback()
        raise


def get_all_customers(db: Session) -> list[Customer]:

    statement = select(Customer).order_by(Customer.created_at.desc())

    return list(db.scalars(statement).all())


def get_customer_by_id(
    db: Session,
    customer_id: UUID,
) -> Customer | None:

    return db.get(Customer, customer_id)


def update_customer(
    db: Session,
    customer_id: UUID,
    customer_data: CustomerUpdate,
    modified_by: UUID,
) -> Customer | None:

    try:
        customer = db.get(Customer, customer_id)

        if customer is None:
            return None

        # Only include fields explicitly provided in the request.
        update_data = customer_data.model_dump(exclude_unset=True)

        old_values = {}
        new_values = {}

        # Capture the actual changes.
        for field, new_value in update_data.items():

            old_value = getattr(customer, field)

            if old_value != new_value:
                old_values[field] = old_value
                new_values[field] = new_value

                setattr(customer, field, new_value)

        # Avoid creating unnecessary audit records.
        if not new_values:
            return customer

        add_audit_log(
            db,
            record_type="CUSTOMER",
            record_id=customer.id,
            action="UPDATE",
            modified_by=modified_by,
            old_values=old_values,
            new_values=new_values,
        )

        db.commit()
        db.refresh(customer)

        return customer

    except Exception:
        db.rollback()
        raise


def update_customer_status(
    db: Session,
    customer_id: UUID,
    status_data: CustomerStatusUpdate,
    modified_by: UUID,
) -> Customer | None:

    try:
        customer = db.get(Customer, customer_id)

        if customer is None:
            return None

        old_status = customer.status
        new_status = status_data.status

        # No operation is needed if the status is unchanged.
        if old_status == new_status:
            return customer

        customer.status = new_status

        add_audit_log(
            db,
            record_type="CUSTOMER",
            record_id=customer.id,
            action="STATUS_CHANGE",
            modified_by=modified_by,
            old_values={"status": old_status},
            new_values={"status": new_status},
        )

        db.commit()
        db.refresh(customer)

        return customer

    except Exception:
        db.rollback()
        raise