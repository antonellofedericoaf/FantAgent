"""Reuse the private league endpoints under an independent Premier storage scope."""
from fastapi import APIRouter,Depends,Request
from fastapi.routing import APIRoute
from app.web.managed_league_routes import router as existing,identity
from app.database.connection import engine
from app.services.t90_league_scope import LeagueScope,current_scope,require_scope_storage


async def premier_scope(request:Request):
    user=identity(request)
    scope=LeagueScope()
    with engine.connect() as c:
        require_scope_storage(c,scope)
    original=request.state.user
    # In the new game, only the platform SuperUser has a global administration bypass.
    request.state.user={**original,"role":"admin" if original.get("is_superuser") else "user"}
    from app.services.site_access_service import SiteAccessService
    SiteAccessService.authorize(request,request.state.user,SiteAccessService.get())
    token=current_scope.set(scope)
    try:
        yield
    finally:
        current_scope.reset(token)
        request.state.user=original


router=APIRouter(tags=["Premier fantasy leagues"],dependencies=[Depends(premier_scope)])
for route in existing.routes:
    if isinstance(route,APIRoute) and route.path.startswith("/api/leagues"):
        suffix=route.path.removeprefix("/api/leagues")
        router.add_api_route("/api/leagues/competitions/premier-league/fantasy"+suffix,route.endpoint,
            methods=list(route.methods),dependencies=route.dependencies,
            response_model=route.response_model,name="premier_"+route.name)
