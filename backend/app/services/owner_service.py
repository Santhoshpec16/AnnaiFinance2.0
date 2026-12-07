
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.owner import Owner
from app.schemas.owner import OwnerSetupRequest, OwnerLoginRequest


# Shared PostgreSQL advisory lock for owner-management operations.
OWNER_LOCK_SQL = text(
    "SELECT pg_advisory_xact_lock(20261207, 1)"
)


def create_initial_owner(
    db: Session,
    owner_data: OwnerSetupRequest
) -> Owner:
    try:
        # Prevent simultaneous initial setup requests.
        db.execute(OWNER_LOCK_SQL)

        # Check whether an owner already exists.
        owner_count = db.scalar(
            select(func.count()).select_from(Owner)
        )

        if owner_count > 0:
            raise ValueError(
                "Initial owner has already been registered."
            )

        # Create the first owner.
        owner = Owner(
            full_name=owner_data.full_name,
            username=owner_data.username,
            email=owner_data.email,
            password_hash=hash_password(owner_data.password),
            is_active=True
        )

        db.add(owner)
        db.commit()
        db.refresh(owner)

        return owner

    except Exception:
        db.rollback()
        raise


def create_additional_owner(
    db: Session,
    owner_data: OwnerSetupRequest
) -> Owner:
    try:
        # Serialize owner creation operations.
        db.execute(OWNER_LOCK_SQL)

        # Count all owners, including inactive owners.
        owner_count = db.scalar(
            select(func.count()).select_from(Owner)
        )

        if owner_count >= 4:
            raise ValueError(
                "Maximum limit of four owners reached."
            )

        # Create the additional owner.
        owner = Owner(
            full_name=owner_data.full_name,
            username=owner_data.username,
            email=owner_data.email,
            password_hash=hash_password(owner_data.password),
            is_active=True
        )

        db.add(owner)
        db.commit()
        db.refresh(owner)

        return owner

    except Exception:
        db.rollback()
        raise


def authenticate_owner(
    db: Session,
    login_data: OwnerLoginRequest
) -> Owner:

    owner = db.scalar(
        select(Owner).where(
            Owner.username == login_data.username
        )
    )

    # Use the same error for unknown, inactive and incorrect credentials.
    if owner is None or not owner.is_active:
        raise ValueError("Invalid username or password.")

    if not verify_password(
        login_data.password,
        owner.password_hash
    ):
        raise ValueError("Invalid username or password.")

    return owner


def get_all_owners(db: Session) -> list[Owner]:
    return list(
        db.scalars(
            select(Owner).order_by(Owner.created_at.asc())
        ).all()
    )


def update_owner_status(
    db: Session,
    owner_id: UUID,
    is_active: bool
) -> Owner:
    try:
        # Serialize owner-status changes.
        db.execute(OWNER_LOCK_SQL)

        owner = db.scalar(
            select(Owner).where(Owner.id == owner_id)
        )

        if owner is None:
            raise ValueError("Owner not found.")

        # Prevent deactivation of the last active owner.
        if not is_active and owner.is_active:
            active_count = db.scalar(
                select(func.count())
                .select_from(Owner)
                .where(Owner.is_active.is_(True))
            )

            if active_count <= 1:
                raise ValueError(
                    "Cannot deactivate the last active owner."
                )

        owner.is_active = is_active

        db.commit()
        db.refresh(owner)

        return owner

    except Exception:
        db.rollback()
        raise
