"""Auth routes for Fyers OAuth2 flow."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.auth.fyers_auth import token_manager

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login")
async def login():
    """Redirect to Fyers OAuth2 authorization page."""
    url = token_manager.generate_auth_url()
    return RedirectResponse(url=url)


@router.get("/callback")
async def callback(request: Request, auth_code: str = "", s: str = ""):
    """Handle OAuth2 callback from Fyers."""
    code = auth_code or request.query_params.get("auth_code", "")
    if not code:
        raise HTTPException(status_code=400, detail="Missing auth_code parameter")

    try:
        token = await token_manager.exchange_auth_code(code)
        return {
            "status": "success",
            "message": "Authentication successful",
            "token_preview": token[:10] + "..." if token else None,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def auth_status():
    """Check current authentication status."""
    return token_manager.get_status()


@router.post("/revoke")
async def revoke():
    """Revoke current token."""
    await token_manager.revoke()
    return {"status": "revoked"}
