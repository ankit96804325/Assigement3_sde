from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.models import Package, User, UserPackage
from app.schemas.schemas import LoginRequest, PackageOut, TokenResponse, UserOut
from app.security.auth import get_current_user, log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def build_user_out(db: Session, user: User) -> UserOut:
    if user.role in ("ADMIN", "HEAD_OFFICE"):
        pkgs = db.query(Package).order_by(Package.id.asc()).all()
    else:
        pkgs = (
            db.query(Package)
            .join(UserPackage, UserPackage.package_id == Package.id)
            .filter(UserPackage.user_id == user.id)
            .order_by(Package.id.asc())
            .all()
        )
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        packages=[PackageOut.model_validate(p) for p in pkgs],
        created_at=user.created_at,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    token = create_access_token(subject=user.id, role=user.role)
    response.set_cookie(
        key="roaddocs_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 8,
    )
    log_audit(db, user.id, "LOGIN", "user", str(user.id), f"Role: {user.role}")
    return TokenResponse(access_token=token, user=build_user_out(db, user))


@router.post("/logout")
def logout(response: Response, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.delete_cookie("roaddocs_token")
    log_audit(db, current_user.id, "LOGOUT", "user", str(current_user.id))
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_out(db, current_user)
