from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.services.auth_service import AuthService
from app.services.clerk_auth_service import ClerkAuthService

router = APIRouter()


@router.get('/api/auth/config')
def auth_config(response: Response):
    response.headers["Cache-Control"] = "no-store"
    if AuthService.provider() == 'local':
        return {'provider': 'local', 'configured': True}
    if AuthService.provider() == 'clerk':
        return ClerkAuthService().public_config()
    raise HTTPException(503, 'Sistema di accesso non configurato.')


class LinkAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


@router.post('/api/auth/link-account')
def link_account(body: LinkAccountRequest, request: Request):
    if AuthService.provider() != 'clerk':
        raise HTTPException(404, 'Operazione non disponibile.')
    service = ClerkAuthService()
    if request.headers.get('origin') not in service.authorized_parties:
        raise HTTPException(403, 'Origine non autorizzata.')
    return {'user': service.link_existing_account(request, body.password)}
