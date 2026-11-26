from pathlib import Path
from typing import Literal
from pydantic import BaseModel

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.services.auth_service import AuthService
from app.services.billing_service import BillingService
from app.services.entitlement_service import EntitlementService

router = APIRouter()


def current_user(request):
    # Independent check protects this router even without the main middleware.
    return EntitlementService.require_user(
        AuthService().user_from_request(request)
    )


def require_same_origin(request):
    # Browser writes must have Origin matching the configured canonical application URL.
    service = BillingService()
    if not service.enabled:
        raise HTTPException(503, "Abbonamenti non ancora configurati.")
    if request.headers.get("origin") != service.origin:
        raise HTTPException(403, "Origine non autorizzata.")
    return service


@router.get("/premium", include_in_schema=False)
def premium_page():
    return FileResponse(Path(__file__).parent / "static" / "premium.html")


@router.get("/api/billing/status")
def billing_status(request: Request):
    return BillingService().status(current_user(request))


@router.get("/api/account/entitlements")
def entitlements(request: Request):
    return EntitlementService.account(current_user(request))


class CheckoutRequest(BaseModel):
    offer_code: Literal["monthly", "semiannual", "annual"] = "monthly"


@router.post("/api/billing/checkout")
def checkout(request: Request, body: CheckoutRequest | None = None):
    user = current_user(request)
    return require_same_origin(request).checkout(user, body.offer_code if body else "monthly")


@router.post("/api/billing/portal")
def portal(request: Request):
    user = current_user(request)
    return require_same_origin(request).portal(user)


@router.post("/api/billing/webhook")
async def webhook(request: Request):
    length = request.headers.get("content-length", "0")
    if not length.isdigit():
        raise HTTPException(400, "Lunghezza evento non valida.")
    if int(length) > 1048576:
        raise HTTPException(413, "Evento troppo grande.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 1048576:
            raise HTTPException(413, "Evento troppo grande.")
    return await run_in_threadpool(BillingService().webhook, bytes(raw), request.headers.get("stripe-signature", ""))
