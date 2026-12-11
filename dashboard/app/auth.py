import hmac
from fastapi import Cookie, HTTPException, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from app.config import settings

COOKIE_NAME = "dashboard_session"
_serializer = URLSafeTimedSerializer(settings.session_secret_key, salt="privora-admin")


def verify_admin_credentials(username: str, password: str) -> bool:
    user_ok = hmac.compare_digest(username.encode("utf-8"), settings.dashboard_admin_user.encode("utf-8"))
    pass_ok = hmac.compare_digest(password.encode("utf-8"), settings.dashboard_admin_password.encode("utf-8"))
    return user_ok and pass_ok


def create_session_cookie(response: Response, username: str) -> None:
    token = _serializer.dumps({"sub": username})
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def require_admin_session(dashboard_session: str | None = Cookie(default=None)) -> str:
    if not dashboard_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan. Silakan login terlebih dahulu.",
        )
    try:
        payload = _serializer.loads(dashboard_session, max_age=settings.session_max_age_seconds)
        username = payload.get("sub")
        if not username:
            raise BadSignature("Invalid payload")
        return username
    except (SignatureExpired, BadSignature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi tidak valid atau telah kedaluwarsa.",
        )