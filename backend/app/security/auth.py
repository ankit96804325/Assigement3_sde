from typing import List, Optional
from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.models import AuditLog, Document, Package, User, UserPackage

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    token_query: Optional[str] = Query(default=None, alias="token"),
    db: Session = Depends(get_db),
) -> User:
    token: Optional[str] = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif "roaddocs_token" in request.cookies:
        token = request.cookies.get("roaddocs_token")
    elif token_query:
        token = token_query

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist",
        )
    return user


def require_roles(*allowed_roles: str):
    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(allowed_roles)}",
            )
        return current_user

    return _role_checker


require_admin = require_roles("ADMIN")


def get_authorized_package_ids(db: Session, user: User) -> List[int]:
    """Return all package IDs the user is authorized to access.
    ADMIN and HEAD_OFFICE can access all packages.
    ENGINEER can access assigned packages plus global ('ALL') packages.
    """
    if user.role in ("ADMIN", "HEAD_OFFICE"):
        return [p.id for p in db.query(Package.id).all()]

    assigned_ids = {
        up.package_id
        for up in db.query(UserPackage.package_id).filter(UserPackage.user_id == user.id).all()
    }
    global_ids = {
        p.id for p in db.query(Package.id).filter(Package.is_global == True).all()  # noqa: E712
    }
    return sorted(assigned_ids | global_ids)


def can_access_document(db: Session, user: User, document: Document) -> bool:
    if user.role in ("ADMIN", "HEAD_OFFICE"):
        return True
    allowed_ids = set(get_authorized_package_ids(db, user))
    return document.package_id in allowed_ids


def log_audit(
    db: Session,
    user_id: Optional[int],
    action: str,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
) -> None:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details=details,
    )
    db.add(entry)
    db.commit()
