from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.jwt import create_access_token
from app.db.database import get_db
from app.models.owner import Owner
from app.schemas.owner import (
    OwnerResponse,
    OwnerSetupRequest,
    OwnerLoginRequest,
    TokenResponse
)
from app.services.owner_service import (
    create_initial_owner,
    authenticate_owner
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/setup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED
)
def setup_owner(
    owner_data: OwnerSetupRequest,
    db: Session = Depends(get_db)
):
    try:
        owner = create_initial_owner(db, owner_data)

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

    token = create_access_token(str(owner.id))

    return TokenResponse(
        access_token=token,
        owner=owner
    )


@router.post(
    "/login",
    response_model=TokenResponse
)
def login(
    login_data: OwnerLoginRequest,
    db: Session = Depends(get_db)
):
    try:
        owner = authenticate_owner(db, login_data)

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = create_access_token(str(owner.id))

    return TokenResponse(
        access_token=token,
        owner=owner
    )


@router.get(
    "/me",
    response_model=OwnerResponse
)
def get_my_profile(
    current_owner: Owner = Depends(get_current_owner)
):
    return current_owner