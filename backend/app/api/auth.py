from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from ..core.security import SESSION_S, hash_password, make_token, verify_password
from ..db.models import AuditLog, User
from ..db.session import get_session
from .deps import COOKIE, actor, current_user, require_admin

router = APIRouter(prefix="/api", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str
    password: str | None = None
    role: str = "guard"
    active: bool = True


def _check_password(pw: str) -> None:
    if len(pw) < 4:
        raise HTTPException(400, "Parola en az 4 karakter olmalı")


def _public(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "active": u.active}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, s: Session = Depends(get_session)):
    u = s.exec(select(User).where(User.username == body.username)).first()
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Parola hatalı")
    token = make_token(u.id, request.app.state.settings.secret_key)
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=SESSION_S)
    s.add(AuditLog(user=u.username, action="login"))
    s.commit()
    return {"user": _public(u), "token": token}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/auth/accounts")
def accounts(s: Session = Depends(get_session)):
    """Giriş ekranında seçilecek hesaplar (oturum gerekmez; sakin hesapları listelenmez)."""
    users = s.exec(select(User).where(User.active, User.role.in_(("admin", "guard")))).all()
    return [{"id": u.id, "username": u.username, "role": u.role}
            for u in sorted(users, key=lambda u: (u.role != "admin", u.username.lower()))]


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return _public(user)


@router.get("/users")
def list_users(_: User = Depends(require_admin), s: Session = Depends(get_session)):
    return [_public(u) for u in s.exec(select(User))]


@router.post("/users")
def create_user(body: UserIn, admin: User = Depends(require_admin), s: Session = Depends(get_session)):
    if body.role not in ("admin", "guard", "resident"):
        raise HTTPException(400, "Geçersiz rol")
    if not body.password:
        raise HTTPException(400, "Parola gerekli")
    _check_password(body.password)
    if s.exec(select(User).where(User.username == body.username)).first():
        raise HTTPException(409, "Bu kullanıcı adı zaten var")
    u = User(username=body.username, password_hash=hash_password(body.password), role=body.role,
             active=body.active)
    s.add(u)
    s.add(AuditLog(user=actor(admin), action="user_create", target=body.username))
    s.commit()
    s.refresh(u)
    return _public(u)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserIn, admin: User = Depends(require_admin),
                s: Session = Depends(get_session)):
    u = s.get(User, uid)
    if not u:
        raise HTTPException(404)
    u.role, u.active = body.role, body.active
    if body.password:
        _check_password(body.password)
        u.password_hash = hash_password(body.password)
    s.add(u)
    s.add(AuditLog(user=actor(admin), action="user_update", target=u.username))
    s.commit()
    return _public(u)
