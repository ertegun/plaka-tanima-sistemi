from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from ..core.security import read_token
from ..db.models import User
from ..db.session import get_session

COOKIE = "pb_session"


def current_user(request: Request, s: Session = Depends(get_session)) -> User:
    token = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    uid = read_token(token, request.app.state.settings.secret_key) if token else None
    user = s.get(User, uid) if uid else None
    if not user or not user.active:
        raise HTTPException(401, "Oturum gerekli")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Bu işlem için admin yetkisi gerekli")
    return user


def actor(user: User) -> str:
    return f"user:{user.id}:{user.username}"
