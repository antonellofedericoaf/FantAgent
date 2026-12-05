"""Shared-list roster construction and atomic, budgeted weekly transfers."""
from app.services.managed_league_common import *
from app.services.managed_league_market import listed_players
from app.services.managed_league_lineups import freeze_due
from app.services.league_listone_windows import market_window
from app.services.league_file_parser import normalize

def require_listone(s):
    if s["settings"].get("roster_mode")!="listone":
        fail("Questa operazione è disponibile nelle leghe a listone.",409)
    if s["status"]=="ARCHIVED":
        fail("La stagione è archiviata.",409)

def price(p,settings):
    value=p.get("mantra_current") if settings["game_mode"]=="mantra" else p.get("classic_current")
    return int(value) if value is not None and value>0 else None

def pool(c,sid,s):
    return {p["player_id"]:{**p,"price":price(p,s["settings"])}
        for p in listed_players(c,sid,s["season"],include_owned=True)}

def window(c,s):
    result=market_window(c,s["season"],s["settings"].get("market_reopen_hours",12))
    if not s["settings"]["market_open"]:
        result={**result,"open":False,"reason":"Il mercato è stato chiuso dall’amministratore."}
    return result

class LeagueListoneService:
    @staticmethod
    def create_team(lid,sid,user,name):
        name=name.strip()
        if not name or len(name)>100:
            fail("Inserisci un nome squadra da 1 a 100 caratteri.")
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,admin=True,lock=True)
            require_listone(s)
            if one(c,"SELECT id FROM league_competitions WHERE season_id=:s",s=sid):
                fail("Le squadre vanno create prima del calendario.",409)
            teams=rows(c,"SELECT id,name_key FROM league_teams WHERE season_id=:s",s=sid)
            if len(teams)>=s["max_teams"]:
                fail("Raggiunto il numero massimo di squadre della lega.",409)
            key=normalize(name)
            if not key or any(t["name_key"]==key for t in teams):
                fail("Esiste già una squadra con questo nome.",409)
            tid=uid()
            run(c,"""INSERT INTO league_teams(id,league_id,season_id,team_name,name_key,credits,roster_status)
                VALUES(:i,:l,:s,:n,:k,:b,'DRAFT')""",i=tid,l=lid,s=sid,n=name,k=key,b=s["initial_budget"])
            run(c,"UPDATE league_seasons SET status='ACTIVE' WHERE id=:s",s=sid)
            movement=log(c,sid,user,"CREAZIONE_SQUADRA","Creata squadra "+name,{"team_id":tid,"budget":s["initial_budget"]})
            run(c,"INSERT INTO league_credit_ledger(team_id,movement_id,amount,balance_after) VALUES(:t,:m,:b,:b)",
                t=tid,m=movement,b=s["initial_budget"])
        return {"team_id":tid}

    @staticmethod
    def view(lid,sid,tid,user):
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,lock=True)
            require_listone(s)
            team=own_team(c,sid,tid,user)
            state=window(c,s)
            current=rosters(c,sid,tid)
            players=pool(c,sid,s)
            used=one(c,"SELECT used FROM league_listone_changes WHERE team_id=:t AND real_round=:r",t=tid,r=state["round"])
            for p in current:
                q=players.get(p["player_id"])
                if q is None or q["price"] is None:
                    players[p["player_id"]]={**p,"price":p["purchase_price"],"quote_id":None,"can_buy":False}
                else:
                    players[p["player_id"]]={**q,"role":p["role"],"mantra_roles":p["mantra_roles"]}
            return {"team":team,"roster":current,"players":list(players.values()),"window":state,
                "used":used["used"] if used else 0,"limit":s["settings"].get("weekly_change_limit",25),
                "sale_rule":"current_quote","initial":team["roster_status"]=="DRAFT"}

    @staticmethod
    def save(lid,sid,tid,user,payload):
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,lock=True)
            require_listone(s)
            team=own_team(c,sid,tid,user)
            request_hash=fingerprint({"revision":payload.revision,"players":sorted(payload.player_ids),"quotes":payload.quotes})
            previous=one(c,"SELECT * FROM league_listone_requests WHERE team_id=:t AND request_key=:k",t=tid,k=payload.request_key)
            if previous:
                if previous["payload_hash"]!=request_hash:
                    fail("Identificativo richiesta già usato per una modifica diversa.",409)
                return {**previous["response"],"unchanged":True}
            if team["roster_revision"]!=payload.revision:
                fail("La rosa è cambiata in un’altra finestra. Ricarica prima di continuare.",409)
            state=window(c,s)
            if not state["open"]:
                fail(state["reason"],409)
            freeze_due(c,sid)
            old={p["player_id"]:p for p in rosters(c,sid,tid)}
            selected=set(payload.player_ids)
            incoming=selected-set(old);outgoing=set(old)-selected
            initial=team["roster_status"]=="DRAFT"
            if not initial and not incoming:
                return {"saved":True,"unchanged":True,"revision":team["roster_revision"]}
            players=pool(c,sid,s)
            if any(i not in players or players[i]["price"] is None or players[i].get("can_buy") is False for i in incoming):
                fail("Un calciatore selezionato non è acquistabile dal listone aggiornato.",409)
            # Guard every incoming AND outgoing quote: stale prices cannot change the purchase balance silently.
            for pid in incoming|outgoing:
                q=players.get(pid)
                expected=q["quote_id"] if q and q["price"] is not None else None
                if payload.quotes.get(str(pid))!=expected:
                    fail("Le quotazioni sono cambiate: ricarica il listone e verifica il saldo.",409)
            roster=[]
            for pid in payload.player_ids:
                p=old.get(pid) or players[pid]
                mr=p.get("mantra_roles")
                roster.append({**p,"player_id":pid,"mantra_roles":"/".join(mr) if isinstance(mr,list) else mr})
            validate_roster(roster,s["settings"]["game_mode"])
            number=state["round"]
            used=one(c,"SELECT used FROM league_listone_changes WHERE team_id=:t AND real_round=:r",t=tid,r=number)
            count=0 if initial else len(incoming)
            if count+(used["used"] if used else 0)>s["settings"].get("weekly_change_limit",25):
                fail("Limite di cambi per la giornata raggiunto.",409)
            sales={pid:(players.get(pid) or {}).get("price") or old[pid]["purchase_price"] for pid in outgoing}
            proceeds=sum(sales.values());cost=sum(players[pid]["price"] for pid in incoming)
            if team["credits"]+proceeds<cost:
                fail("Crediti insufficienti per confermare questa rosa.",409)
            movement=log(c,sid,user,"ROSA_LISTONE" if initial else "CAMBI_LISTONE",
                "Prima rosa confermata" if initial else str(count)+" cambi a listone",
                {"team_id":tid,"incoming":sorted(incoming),"outgoing":sorted(outgoing),
                 "prices":{str(pid):players[pid]["price"] for pid in incoming},"sales":sales,
                 "cost":cost,"proceeds":proceeds,"round":number,"changes":count})
            if outgoing:
                run(c,"UPDATE league_rosters SET released_at=now() WHERE team_id=:t AND player_id=ANY(:ids) AND released_at IS NULL",t=tid,ids=list(outgoing))
            for p in roster:
                if p["player_id"] not in incoming:
                    continue
                run(c,"""INSERT INTO league_rosters(league_id,season_id,team_id,player_id,role,mantra_roles,purchase_price)
                    VALUES(:l,:s,:t,:p,:r,:m,:v)""",l=lid,s=sid,t=tid,p=p["player_id"],r=p["role"],m=p["mantra_roles"],v=players[p["player_id"]]["price"])
            balance=credit(c,tid,proceeds-cost,movement)
            run(c,"UPDATE league_teams SET roster_status='READY',roster_revision=roster_revision+1 WHERE id=:t",t=tid)
            if count:
                run(c,"""INSERT INTO league_listone_changes(team_id,real_round,used) VALUES(:t,:r,:n)
                    ON CONFLICT(team_id,real_round) DO UPDATE SET used=league_listone_changes.used+EXCLUDED.used""",t=tid,r=number,n=count)
            # Remove only editable future lineups containing sold players; frozen rounds retain ownership and votes.
            invalid=rows(c,"""SELECT l.* FROM league_lineups l JOIN league_rounds r ON r.id=l.round_id
                WHERE l.team_id=:t AND r.locked_at IS NULL AND r.deadline>now()""",t=tid)
            for lineup in invalid:
                if set(lineup["starters"]+lineup["bench"])!=selected:
                    run(c,"INSERT INTO league_lineup_history(round_id,team_id,actor_id,payload) VALUES(:r,:t,:u,CAST(:j AS jsonb))",
                        r=lineup["round_id"],t=tid,u=user["id"],j=dump({"removed_after_market":lineup}))
                    run(c,"DELETE FROM league_lineups WHERE id=:i",i=lineup["id"])
            result={"saved":True,"revision":team["roster_revision"]+1,"credits":balance,"changes":count,"round":number,
                "lineups_cleared":sum(set(l["starters"]+l["bench"])!=selected for l in invalid)}
            run(c,"""INSERT INTO league_listone_requests(team_id,request_key,payload_hash,response)
                VALUES(:t,:k,:h,CAST(:j AS jsonb))""",t=tid,k=payload.request_key,h=request_hash,j=dump(result))
        return result
