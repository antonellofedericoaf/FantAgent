"""Separate game frontend and nonpersistent preview tools."""
from pathlib import Path
from fastapi import APIRouter,Depends,Request,Query
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from app.web.managed_league_routes import identity
from app.web.league_simulator_routes import body_bytes
from app.services.league_roster_parser import parse_rosters,MAX_ROSTER_UPLOAD
from app.services.t90_leagues_preview_service import PreviewMatch,calculate_preview

PROJECT_DIR=Path(__file__).resolve().parents[2]/"T90Leagues"
router=APIRouter(tags=["T90 Leagues"])

@router.get("/T90Leagues",include_in_schema=False)
@router.get("/T90Leagues/",include_in_schema=False)
def game():
    return FileResponse(PROJECT_DIR/"index.html",headers={"Cache-Control":"private, no-store"})

@router.post("/api/leagues/preview/calculate")
def preview_calculate(payload:PreviewMatch,user=Depends(identity)):
    return calculate_preview(payload)

@router.post("/api/leagues/preview/roster-file")
async def preview_rosters(request:Request,filename:str=Query(max_length=200),user=Depends(identity)):
    data=await body_bytes(request,MAX_ROSTER_UPLOAD)
    from fastapi import HTTPException
    try:
        result=await run_in_threadpool(parse_rosters,data,filename,"classic")
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    return {"demo":True,"persisted":False,**result}
