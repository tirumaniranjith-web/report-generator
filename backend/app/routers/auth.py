"""Authentication, user management, and RBAC routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..database import User, get_db
from ..schemas import LoginRequest, TokenResponse, UserCreateRequest
from ..security import (
    create_access_token,
    get_current_user,
    hash_password,
    record_audit_log,
    require_roles,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["auth"])


def ensure_default_users(db: Session) -> None:
    defaults = [
        ("admin", "CERT-In Lead Administrator", "admin", "Admin@CERTIN2026"),
        ("analyst", "Senior AppSec VAPT Analyst", "analyst", "Analyst@CERTIN2026"),
        ("reviewer", "Principal Security Reviewer", "reviewer", "Reviewer@CERTIN2026"),
    ]
    for username, full_name, role, pw in defaults:
        if not db.query(User).filter(User.username == username).first():
            db.add(
                User(
                    username=username,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(pw),
                )
            )
    db.commit()


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username.strip(), User.is_active == True).first()  # noqa: E712
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_log(db, payload.username, "auth.login_failed", "user", payload.username, "Invalid credentials", request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    token = create_access_token(user.username, user.role)
    record_audit_log(db, user.username, "auth.login", "user", user.username, f"Role: {user.role}", request)
    return TokenResponse(
        access_token=token,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else "",
        }
        for u in users
    ]


@router.post("/users")
def create_user(
    payload: UserCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    if db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=400, detail="Username already exists.")
    user = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit_log(db, admin.username, "auth.create_user", "user", user.username, f"Role: {user.role}", request)
    return {"id": user.id, "username": user.username, "full_name": user.full_name, "role": user.role}
