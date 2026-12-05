
"""Versioned post-match publications. Statistical calculations remain private previews."""
from app.services.managed_league_common import *
from app.services.league_vt90_lineup_service import confirmed_vt90_sv
from app.services.vt90_service import Vt90Service
from app.services.vt90_official_records import public_player


def fixture_preview(c,season_name,mid):
    match=one(c,"SELECT * FROM matches WHERE id=:i AND football_season=:s",i=mid,s=season_name)
    if not match:
        fail("Partita non trovata.",404)
    fixture=next((f for f in fixtures(c,season_name) if f["match_id"]==mid),None)
    issues=[]
    if not fixture:
        issues.append("Partita non collegata al calendario Serie A.")
    finished=str(match["status"] or "").lower() in {"finished","ft","aet","pen","completed","after_extra_time","after_penalties"}
    if not finished or (fixture and fixture["status"] not in {"FT","AET","PEN"}):
        issues.append("La partita non risulta conclusa.")
    records=rows(c,"""SELECT a.id AS appearance_id,a.player_id,a.played,a.minutes,a.starter,
        v.model_version,v.data_version,v.input_hash,v.input_data AS inputs,v.vt90,v.coverage,v.breakdown,
        v.fantasy_breakdown,v.context,p.name AS player,st.raw_stats
        FROM appearances a JOIN players p ON p.id=a.player_id
        LEFT JOIN vt90_ratings v ON v.appearance_id=a.id AND v.model_version=:model
        LEFT JOIN appearance_advanced_stats st ON st.appearance_id=a.id AND st.source=a.source
        WHERE a.match_id=:m AND a.source='api_football' ORDER BY a.id""",
        m=mid,model=Vt90Service.MODEL_VERSION)
    quotes=rows(c,"""SELECT DISTINCT ON(q.player_id) q.player_id,q.external_player_id AS listone_id,
        q.player_name AS listone_name,q.classic_role,q.team_code FROM fantacalcio_quotation_snapshots q
        JOIN fantacalcio_import_runs ir ON ir.id=q.run_id WHERE ir.season=:s
        ORDER BY q.player_id,q.captured_at DESC,q.id DESC""",s=season_name)
    quotes={q["player_id"]:q for q in quotes}
    version=Vt90Service.version(c)
    if sum(bool(r["played"] or (r["minutes"] or 0)>0) for r in records)<22:
        issues.append("Distinte o statistiche dei partecipanti incomplete.")
    players={}
    for raw in records:
        pid=(raw.get("context") or {}).get("player_id",raw["player_id"])
        played=raw["played"] is True or (raw["minutes"] or 0)>0
        inputs=raw["inputs"] or {}
        row={"player_id":pid,"player":raw["player"],"played":raw["played"],"minutes":raw["minutes"],
            "vt90":raw["vt90"],"sv_reason":(raw["breakdown"] or {}).get("motivo_sv"),
            "inputs":inputs,"breakdown":raw["breakdown"],"coverage":raw["coverage"],
            "context":raw["context"],"fantasy_breakdown":raw["fantasy_breakdown"],"appearance":"unknown",**quotes.get(pid,{})}
        if played:
            if raw["data_version"]!=version or raw["inputs"] is None:
                issues.append(raw["player"]+": ricalcolo VT90 aggiornato necessario.")
            if not raw["raw_stats"]:
                issues.append(raw["player"]+": statistiche mancanti.")
            if raw["minutes"] is None:
                issues.append(raw["player"]+": minuti mancanti.")
            if raw["vt90"] is not None:
                row["appearance"]="played"
                missing=(raw["fantasy_breakdown"] or {}).get("mancanti")
                if missing is None or missing:
                    issues.append(raw["player"]+": contatori bonus/malus incompleti.")
            elif confirmed_vt90_sv(row):
                row["appearance"]="sv"
            else:
                issues.append(raw["player"]+": voto o S.V. non determinabile.")
        elif raw["played"] is False or raw["minutes"]==0:
            row.update(appearance="sv",sv_reason="non_ha_giocato")
        else:
            issues.append(raw["player"]+": partecipazione da verificare.")
        if str(pid) in players:
            issues.append("Identità doppia da risolvere: "+raw["player"])
        players[str(pid)]=row
    drafts=rows(c,"""SELECT id,status,revision,id_giocatore,suggested_code,gravita,applied_automatically,
        source_player_name,stat_key,manual_event_id FROM vt90_review_drafts
        WHERE season=:s AND (id_partita=:m OR (source_date=to_date(:date,'DD.MM.YY')
        AND source_home=:home AND source_away=:away)) ORDER BY id""",
        s=season_name,m=mid,date=match["date"],home=match["home_team"],away=match["away_team"])
    if any(d["status"]=="pending" for d in drafts):
        issues.append("Completa la revisione delle segnalazioni ancora in attesa.")
    events=rows(c,"""SELECT id,id_giocatore,codice_evento,gravita,revision,deleted_at
        FROM vt90_manual_events WHERE id_partita=:m ORDER BY id""",m=mid)
    sources=rows(c,"""SELECT kind,max(imported_at) AS imported_at FROM api_football_datasets
        WHERE season=:s AND local_match_id=:m GROUP BY kind ORDER BY kind""",s=season_name,m=mid)
    payload={"match":{k:match.get(k) for k in ("id","home_team","away_team","home_score","away_score","date")},
        "players":players,"drafts":drafts,"events":events,"fixture":fixture,"model":Vt90Service.MODEL_VERSION}
    # Include the actual source values, rather than a global revision changed by unrelated games.
    source={"payload":payload,"raw":[{k:r[k] for k in ("appearance_id","played","minutes","starter","raw_stats","input_hash")} for r in records]}
    fp=fingerprint(source)
    previous=one(c,"SELECT id,revision,source_fingerprint,published_at FROM vt90_publications WHERE match_id=:m ORDER BY revision DESC LIMIT 1",m=mid)
    automatic=[str(d["id"])+":"+str(d["revision"]) for d in drafts if d["status"]=="approved" and d["applied_automatically"] and d["gravita"]=="AUTO_OPTA"]
    return {"match":match,"fixture":fixture,"players":list(players.values()),"drafts":drafts,"events":events,
        "sources":sources,"issues":sorted(set(issues)),"ready":not issues,"fingerprint":fp,"automatic_ack":automatic,
        "publication":previous,"changed_since_publication":bool(previous and previous["source_fingerprint"]!=fp),"_payload":payload}


class Vt90PublicationService:
    @staticmethod
    def list(season_name,number):
        with engine.connect() as c:
            games=fixtures(c,season_name,number)
            result=[]
            for f in games:
                publication=one(c,"SELECT revision,published_at FROM vt90_publications WHERE match_id=:m ORDER BY revision DESC LIMIT 1",m=f["match_id"]) if f["match_id"] else None
                drafts=run(c,"SELECT count(*) FROM vt90_review_drafts WHERE season=:s AND id_partita=:m AND status='pending'",s=season_name,m=f["match_id"]).scalar_one()
                result.append({**f,"publication":publication,"pending_drafts":drafts,
                    "validation_status":"VALIDATED" if publication else "PENDING_VALIDATION" if f["status"] in {"FT","AET","PEN"} else "SCHEDULED"})
            return result

    @staticmethod
    def preview(season_name,mid):
        with engine.connect() as c:
            result=fixture_preview(c,season_name,mid)
        result.pop("_payload")
        return result

    @staticmethod
    def publish(season_name,mid,user,expected_fingerprint,automatic_ack):
        from app.services.vt90_manual_event_service import lock_season
        with engine.begin() as c:
            lock_season(c,season_name)
            run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:k,0))",k="vt90-publish:"+str(mid))
            preview=fixture_preview(c,season_name,mid)
            if preview["fingerprint"]!=expected_fingerprint:
                fail("I dati sono cambiati dopo l'anteprima. Riapri la revisione.",409)
            if not preview["ready"]:
                fail({"message":"Partita non pubblicabile.","issues":preview["issues"]},409)
            if set(automatic_ack)!=set(preview["automatic_ack"]):
                fail("Conferma gli episodi automatici che desideri mantenere.")
            old=preview["publication"]
            if old and old["source_fingerprint"]==expected_fingerprint:
                return {"published":True,"revision":old["revision"],"unchanged":True}
            revision=(old["revision"] if old else 0)+1
            run(c,"""INSERT INTO vt90_publications(id,match_id,season,round_number,revision,source_fingerprint,model,payload,published_by)
                VALUES(:i,:m,:s,:r,:v,:f,:model,CAST(:j AS jsonb),:u)""",
                i=uid(),m=mid,s=season_name,r=preview["fixture"]["round"],v=revision,f=expected_fingerprint,
                model=Vt90Service.MODEL_VERSION,j=dump(preview["_payload"]),u=user["id"])
        from app.services.managed_league_results import calculate_ready
        calculated=calculate_ready(season_name,preview["fixture"]["round"])
        return {"published":True,"revision":revision,"league_rounds":calculated}

    @staticmethod
    def official(season_name,mid,player_id=None):
        with engine.connect() as c:
            pub=one(c,"SELECT * FROM vt90_publications WHERE match_id=:m AND season=:s ORDER BY revision DESC LIMIT 1",m=mid,s=season_name)
        if not pub:
            fail("Voto in attesa di validazione post-gara.",404)
        if player_id is not None:
            player=pub["payload"]["players"].get(str(player_id))
            if not player:
                fail("Calciatore non presente nella pubblicazione.",404)
            from app.services.vt90_official_records import public_player
            return {**public_player(player),"revision":pub["revision"],"published_at":pub["published_at"],"model":pub["model"]}
        return {"match_id":mid,"revision":pub["revision"],"published_at":pub["published_at"],
            "players":[public_player(p) for p in pub["payload"]["players"].values()],"model":pub["model"]}
