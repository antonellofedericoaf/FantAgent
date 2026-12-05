"""Access configuration and account trial endpoints."""
from fastapi import APIRouter, Body, HTTPException, Request
from app.services.site_access_service import SiteAccessService
from app.services.premium_trial_service import PremiumTrialService

router = APIRouter()


def administrator(request):
    user = getattr(request.state, "user", None)
    if not user or user.get("role") != "admin" or user.get("status", "active") != "active":
        raise HTTPException(403, "Accesso riservato agli amministratori.")
    return user


@router.get("/api/access")
def access(request: Request):
    return SiteAccessService.snapshot(getattr(request.state, "user", None),
                                      getattr(request.state, "access_config", None))


@router.get("/api/admin/access-settings")
def settings(request: Request):
    administrator(request)
    return SiteAccessService.get()


@router.put("/api/admin/access-settings")
def update_settings(request: Request, body: dict = Body(...)):
    return SiteAccessService.update(body, administrator(request))


@router.post("/api/account/trial")
def activate_trial(request: Request):
    return {"trial": PremiumTrialService.start(getattr(request.state, "user", None))}
