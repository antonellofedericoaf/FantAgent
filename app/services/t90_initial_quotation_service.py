"""Initial quotations are a separate experiment. Current game prices and legacy lists are never written."""
import json,math
from pathlib import Path
from sqlalchemy import text
from fastapi import HTTPException
from app.database.connection import engine as default_engine
from app.services.t90_initial_inputs import initial_targets,local_prior_inputs
from app.services.t90_initial_features import build_features,ROLE_CAPS,availability_adjustment
from app.services.t90_market_value_service import lookup_values

MODEL_PATH=Path(__file__).resolve().parents[1]/"config/t90_initial_price_model.json"


def model_prediction(row,model):
    role=row["role"];coefs=model["coefficients"]
    price=coefs.get("intercept",0)+coefs.get("role:"+role,0)
    for name in model["features"]:
        value=row["features"].get(name)
        if value is None:value=model["impute"][role].get(name,0)
        price+=coefs.get(role+":"+name,0)*value
    if model["use_market"]:price*=1+row.get("market_adjustment",0)
    price=availability_adjustment(row,price) if "injury" in row else price
    return min(ROLE_CAPS[role],max(1,price))


class T90InitialQuotationService:
    def __init__(self,competition,season,engine=None):
        self.competition,self.season=competition,season
        self.engine=engine or default_engine
        self.league={"serie-a":135,"premier-league":39,"la-liga":140}.get(competition)
        if self.league is None:raise ValueError("Campionato non valido.")
        self.scope={"league":self.league,"season":season}

    def calculate(self):
        if not MODEL_PATH.exists():raise HTTPException(409,"Modello iniziale ancora da calibrare.")
        model=json.loads(MODEL_PATH.read_text())
        if model["calibration_season"]!=self.season:
            raise HTTPException(409,"Occorre calibrare il modello per questa stagione.")
        targets,cutoff=initial_targets(self.competition,self.season,self.engine)
        prior=int(self.season[:4])-1
        inputs=local_prior_inputs(targets,prior,self.engine)
        market=lookup_values(targets,cutoff)
        rows=build_features(targets,inputs,market)
        output=[]
        for row in rows:
            expected=model_prediction(row,model)
            oof=model.get("oof",{}).get(str(row["player_id"])) if self.league==135 else None
            kind="projection_cross_league" if self.league!=135 else "projection"
            if oof and oof["input_hash"]==row["input_hash"]:
                expected=oof["prediction"];kind="out_of_fold"
            elif oof:kind="inputs_changed_requires_revalidation"
            available=row["identity_resolved"] and row["api_player_id"] is not None
            value=int(round(expected)) if available else None
            features={k:row[k] for k in ["name","role","api_player_id","cutoff","first_seen","roster_snapshot",
                "confidence","history_minutes","history_apps","history_scope","history_competitions","injury","market",
                "depth_chart","depth_chart_source","features","input_hash"]}
            features.update(prediction_kind=kind,market_used=model["use_market"] and bool(row["market_adjustment"]),
                market_adjustment=row["market_adjustment"] if model["use_market"] else 0,
                initial_cap=ROLE_CAPS[row["role"]],prior_season=f"{prior}-{prior+1}",
                model=model["model"],calibration_league=135,validation=model["validation"][model["winner"]],
                experimental=True,current_game_price_changed=False,
                status="available" if available else "identity_missing")
            output.append({"league":self.league,"season":self.season,"player":row["player_id"],
                "price":value,"model":model["model"],"features":json.dumps(features,ensure_ascii=False,allow_nan=False)})
        return output

    def recompute(self):
        output=self.calculate()
        with self.engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key":"t90-initial:"+str(self.league)+":"+self.season})
            if output:c.execute(text("""INSERT INTO t90_initial_quotations
                (league_id,season,player_id,generated_price,model_version,features)
                VALUES(:league,:season,:player,:price,:model,CAST(:features AS jsonb))
                ON CONFLICT(league_id,season,player_id) DO UPDATE SET
                 generated_price=EXCLUDED.generated_price,model_version=EXCLUDED.model_version,
                 features=EXCLUDED.features,revision=t90_initial_quotations.revision+1,
                 calculated_at=now(),updated_at=now()
                WHERE NOT t90_initial_quotations.is_locked AND
                (t90_initial_quotations.generated_price IS DISTINCT FROM EXCLUDED.generated_price OR
                 t90_initial_quotations.features IS DISTINCT FROM EXCLUDED.features)"""),output)
            locked=c.execute(text("""SELECT count(*) FROM t90_initial_quotations
                WHERE league_id=:league AND season=:season AND is_locked"""),self.scope).scalar()
        return {"experimental":True,"players":len(output),"locked_preserved":locked,"current_prices_changed":False}

    def rows(self):
        with self.engine.connect() as c:
            return {r["player_id"]:dict(r) for r in c.execute(text("""SELECT player_id,generated_price,
                COALESCE(manual_price,generated_price) AS price,is_locked,revision,features,model_version
                FROM t90_initial_quotations WHERE league_id=:league AND season=:season"""),self.scope).mappings()}

    @staticmethod
    def authorize(user):
        if not user or user.get("role")!="admin" or not user.get("is_superuser") or user.get("status","active")!="active":
            raise HTTPException(403,"Solo il SuperUser può modificare la quotazione iniziale.")

    def change(self,player_id,price,revision,reason,user):
        self.authorize(user)
        if price is not None and (type(price) is not int or not 1<=price<=60):
            raise HTTPException(422,"Prezzo iniziale non valido.")
        if not isinstance(reason,str) or not 5<=len(reason.strip())<=500:
            raise HTTPException(422,"Inserisci una motivazione da 5 a 500 caratteri.")
        restored=None
        if price is None:
            restored=next((r for r in self.calculate() if r["player"]==player_id),None)
        with self.engine.begin() as c:
            row=c.execute(text("""SELECT * FROM t90_initial_quotations WHERE league_id=:league
                AND season=:season AND player_id=:player FOR UPDATE"""),{**self.scope,"player":player_id}).mappings().first()
            if row is None:raise HTTPException(404,"Quotazione iniziale non trovata.")
            if row["revision"]!=revision:raise HTTPException(409,"Quotazione iniziale cambiata: aggiorna la pagina.")
            generated=restored["price"] if restored else row["generated_price"]
            features=restored["features"] if restored else json.dumps(row["features"])
            effective=price if price is not None else generated
            params={**self.scope,"player":player_id,"actor":user["id"],"old":row["manual_price"] if row["manual_price"] is not None else row["generated_price"],
                "new":effective,"old_manual":row["manual_price"],"manual":price,"reason":reason.strip(),
                "revision":revision+1,"generated":generated,"features":features,"locked":price is not None}
            c.execute(text("""UPDATE t90_initial_quotations SET manual_price=:manual,is_locked=:locked,
                manual_reason=:reason,manual_actor_id=:actor,generated_price=:generated,features=CAST(:features AS jsonb),
                revision=:revision,updated_at=now() WHERE league_id=:league AND season=:season AND player_id=:player"""),params)
            c.execute(text("""INSERT INTO t90_initial_quotation_changes
                (league_id,season,player_id,actor_id,previous_price,new_price,previous_manual_price,new_manual_price,reason,revision)
                VALUES(:league,:season,:player,:actor,:old,:new,:old_manual,:manual,:reason,:revision)"""),params)
        return {"price":effective,"locked":price is not None,"revision":revision+1}

    def history(self,player_id,user):
        self.authorize(user)
        with self.engine.connect() as c:
            return {"items":[dict(r) for r in c.execute(text("""SELECT previous_price,new_price,reason,
                actor_id,revision,created_at FROM t90_initial_quotation_changes
                WHERE league_id=:league AND season=:season AND player_id=:player ORDER BY id DESC"""),
                {**self.scope,"player":player_id}).mappings()]}
