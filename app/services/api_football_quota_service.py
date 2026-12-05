"""Atomic daily API-Football allowance shared by every process, resetting at UTC midnight."""
from datetime import datetime,timedelta,timezone
from sqlalchemy import text
from app.database.connection import engine

DAILY_LIMIT=7500
class DailyQuotaExceeded(RuntimeError):
    pass

def utc_now():
    return datetime.now(timezone.utc)

class ApiFootballQuotaService:
    def __init__(self,db=None):
        self.engine=db or engine

    def reserve(self):
        day=utc_now().date()
        with self.engine.begin() as c:
            c.execute(text("INSERT INTO api_football_daily_usage(day) VALUES(:d) ON CONFLICT DO NOTHING"),{"d":day})
            row=c.execute(text("SELECT * FROM api_football_daily_usage WHERE day=:d FOR UPDATE"),{"d":day}).mappings().one()
            if row["used"]>=DAILY_LIMIT or row["provider_remaining"]==0:
                raise DailyQuotaExceeded("Quota giornaliera API-Football esaurita. Riprendi dopo il rinnovo della quota.")
            c.execute(text("""UPDATE api_football_daily_usage SET used=used+1,pending=pending+1,
                provider_remaining=CASE WHEN provider_remaining IS NULL THEN NULL ELSE GREATEST(0,provider_remaining-1) END,
                updated_at=now() WHERE day=:d"""),{"d":day})
        return day

    def observe(self,day,limit=None,remaining=None):
        if not isinstance(limit,int) or limit<=0:limit=None
        if not isinstance(remaining,int) or remaining<0:remaining=None
        with self.engine.begin() as c:
            row=c.execute(text("SELECT * FROM api_football_daily_usage WHERE day=:d FOR UPDATE"),{"d":day}).mappings().one()
            pending=max(0,row["pending"]-1)
            known_limit=limit or row["provider_limit"] or DAILY_LIMIT
            # Keep outstanding/uncertain reservations charged. Late responses may
            # lower the remaining allowance, never replenish it within the same day.
            used=max(row["used"],known_limit-remaining+pending) if remaining is not None else row["used"]
            left=row["provider_remaining"]
            if remaining is not None:left=min(left,remaining) if left is not None else remaining
            c.execute(text("""UPDATE api_football_daily_usage SET used=:u,pending=:p,provider_limit=:lim,
                provider_remaining=:left,updated_at=now() WHERE day=:d"""),
                {"d":day,"u":used,"p":pending,"lim":known_limit,"left":left})

    def status(self):
        now=utc_now();day=now.date()
        with self.engine.connect() as c:
            row=c.execute(text("SELECT * FROM api_football_daily_usage WHERE day=:d"),{"d":day}).mappings().first()
        used=row["used"] if row else 0
        remaining=max(0,DAILY_LIMIT-used)
        if row and row["provider_remaining"] is not None:remaining=min(remaining,row["provider_remaining"])
        return {"limit":DAILY_LIMIT,"used":used,"remaining":remaining,"day":day.isoformat(),
            "provider_remaining":row["provider_remaining"] if row else None,
            "resets_at":datetime.combine(day+timedelta(days=1),datetime.min.time(),timezone.utc).isoformat()}
