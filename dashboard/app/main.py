from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from app.auth import (
    clear_session_cookie,
    create_session_cookie,
    require_admin_session,
    verify_admin_credentials,
)
from app.ocs_client import OCSUpstreamError, fetch_dashboard_summary
from app.schemas import DashboardSummaryResponse, LoginRequest

app = FastAPI(title="PRIVORA Storage Usage Dashboard", version="1.0.0")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/auth/login")
async def login(payload: LoginRequest, response: Response) -> dict:
    if not verify_admin_credentials(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password administrator salah.",
        )
    create_session_cookie(response, payload.username)
    return {"status": "ok", "username": payload.username}


@app.post("/api/auth/logout")
async def logout(
    response: Response,
    _admin: str = Depends(require_admin_session),
    x_requested_with: str | None = Header(default=None),
) -> dict:
    if x_requested_with != "XMLHttpRequest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Header CSRF tidak valid.",
        )
    clear_session_cookie(response)
    return {"status": "logged_out"}


@app.get("/api/dashboard/summary", response_model=DashboardSummaryResponse)
async def get_summary(_admin: str = Depends(require_admin_session)):
    try:
        return await fetch_dashboard_summary()
    except OCSUpstreamError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )