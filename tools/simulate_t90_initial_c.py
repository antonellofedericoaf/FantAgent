"""Offline, constrained C simulation. Does not publish prices or replace frozen A/B."""
import csv
import argparse
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
from scipy.optimize import nnls, lsq_linear
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"))
from analyze_t90_initial_prices import load_rows, fold, metrics, selection_loss, price_fingerprints
from app.database.connection import engine
from app.services.t90_initial_inputs import initial_targets, local_prior_inputs
from app.services.t90_initial_features import ROLE_CAPS, availability_adjustment
from app.services.t90_initial_trial_features import (TRIAL_FEATURES, load_availability, build_trial_features)
from app.services.t90_market_value_service import lookup_values

MODEL = "t90-initial-offline-c-0.1"

class ConstrainedPrice:
    """Role-specific nonnegative production effects; conceded goals can only reduce GK prices."""
    def __init__(self, features=TRIAL_FEATURES, alpha=10., tail_weight=1.):
        self.features, self.alpha, self.tail_weight = list(features), alpha, tail_weight
        self.models = {}

    def vector(self, row, impute):
        return np.array([(row["trial_features"][f] if row["trial_features"][f] is not None else impute[f])
                         *(-1 if f=="conceded_90" else 1) for f in self.features],dtype=float)

    def fit(self, rows):
        for role in ROLE_CAPS:
            group = [r for r in rows if r["role"]==role]
            impute = {}
            for f in self.features:
                values = [r["trial_features"][f] for r in group if r["trial_features"][f] is not None]
                impute[f] = float(np.median(values)) if values else 0.
            x = np.array([self.vector(r,impute) for r in group])
            # Undo the declared availability discount for fitting the healthy-player value.
            y = np.array([1+(r["initial"]-1)/(availability_adjustment(r,2)-1) for r in group])
            weights = np.array([self.tail_weight if r["initial"]>=15 else 1. for r in group])
            mean = np.average(x,axis=0,weights=weights)
            scale = np.sqrt(np.average((x-mean)**2,axis=0,weights=weights))
            scale[scale<1e-8] = 1.
            ymean = float(np.average(y,weights=weights))
            xx = (x-mean)/scale
            system = np.vstack([xx*np.sqrt(weights[:,None]),np.eye(len(self.features))*np.sqrt(self.alpha)])
            target = np.concatenate([(y-ymean)*np.sqrt(weights),np.zeros(len(self.features))])
            minimum = np.array([.05*scale[i] if f in ("expected_bonus","expected_bonus_memory","expected_bonus_adaptive") and role!="P" else 0.
                                for i,f in enumerate(self.features)])
            if "tactical_advantage" in self.features:
                upper = np.array([3*scale[i] if f=="tactical_advantage" else np.inf for i,f in enumerate(self.features)])
                fit = lsq_linear(system,target,bounds=(minimum,upper),tol=1e-10,max_iter=1000)
                if not fit.success:
                    raise RuntimeError("Constrained tactical fit did not converge")
                beta = fit.x
            else:
                beta,_ = nnls(system,target-system@minimum,maxiter=10000)
                beta += minimum
            self.models[role] = {"impute":impute,"mean":mean,"scale":scale,"beta":beta,"intercept":ymean}
        return self

    def predict(self, rows):
        result = []
        for r in rows:
            model = self.models[r["role"]]
            raw = model["intercept"]+((self.vector(r,model["impute"])-model["mean"])/model["scale"])@model["beta"]
            result.append(min(ROLE_CAPS[r["role"]],max(1.,availability_adjustment(r,float(raw)))))
        return np.array(result)

    def artifact(self):
        return {role:{"intercept":m["intercept"],"impute":m["impute"],
                      "mean":m["mean"].tolist(),"scale":m["scale"].tolist(),"beta":m["beta"].tolist(),
                      "effects":{f:float(m["beta"][i]/m["scale"][i])*(-1 if f=="conceded_90" else 1)
                                 for i,f in enumerate(self.features)}} for role,m in self.models.items()}

def tune(rows, features, weight):
    scores = []
    for alpha in (1.,10.,100.):
        pred = np.zeros(len(rows))
        for inner in range(3):
            train = [r for r in rows if fold(r,3,"inner")!=inner]
            ids = [i for i,r in enumerate(rows) if fold(r,3,"inner")==inner]
            model = ConstrainedPrice(features,alpha,weight).fit(train)
            pred[ids] = model.predict([rows[i] for i in ids])
        scores.append((selection_loss(rows,pred),alpha))
    return min(scores)[1]

def protected_fingerprints():
    from sqlalchemy import text
    values = price_fingerprints()
    with engine.connect() as c:
        values["initial_prices"] = hashlib.sha256(json.dumps([list(r) for r in c.execute(text(
            "SELECT league_id,season,player_id,generated_price,manual_price,is_locked,revision FROM t90_initial_quotations ORDER BY 1,2,3"))],
            default=str).encode()).hexdigest()
    for filename in ("app/config/t90_initial_price_model.json","app/config/t90_initial_experiments.json"):
        values[filename] = hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()
    return values

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--extended",action="store_true",help="Compare two-season memory and tactical-role candidates using completed 2024 history.")
    args=parser.parse_args()
    version="t90-initial-offline-c-0.2" if args.extended else MODEL
    before = protected_fingerprints()
    labels,audit = load_rows()
    targets,cutoff = initial_targets("serie-a","2026-2027")
    inputs = local_prior_inputs(targets,2025)
    availability = load_availability(targets,inputs,engine)
    enriched = build_trial_features(targets,inputs,lookup_values(targets,cutoff),availability)
    if args.extended:
        from app.services.t90_initial_trial_extensions import add_extensions
        older=local_prior_inputs(targets,2024)
        resolved={t["api_player_id"] for t in targets if t["api_player_id"] is not None}
        if not resolved <= older["cached_complete_ids"]:
            raise RuntimeError("Complete the 2024 exact-ID import before evaluating extended C")
        add_extensions(enriched,inputs,older)
    byid = {r["player_id"]:r for r in enriched}
    rows = [{**byid[l["id"]],"id":l["id"],"initial":l["initial"],"current":l["current"],"group":l["group"]}
            for l in labels if l["id"] in byid]
    variants = {"production":([f for f in TRIAL_FEATURES if f!="market_log"],1.),
                "production_market":(TRIAL_FEATURES,1.),
                "production_market_balanced":(TRIAL_FEATURES,3.)}
    if args.extended:
        memory=[f+"_memory" if f in ("expected_bonus","expected_key_passes","expected_shots_on") else f for f in TRIAL_FEATURES]
        variants["production_market_memory"]=(memory,3.)
        variants["production_market_memory_tactical"]=(memory+["tactical_advantage"],3.)
        adaptive=[f.replace("_memory","_adaptive") for f in memory]
        variants["production_market_adaptive"]=(adaptive,3.)
        variants["production_market_adaptive_tactical"]=(adaptive+["tactical_advantage"],3.)
    results,predictions = {},{}
    for name,(features,weight) in variants.items():
        pred = np.zeros(len(rows)); alphas = []
        for outer in range(5):
            train = [r for r in rows if fold(r,5,"outer")!=outer]
            ids = [i for i,r in enumerate(rows) if fold(r,5,"outer")==outer]
            alpha = tune(train,features,weight); alphas.append(alpha)
            pred[ids] = ConstrainedPrice(features,alpha,weight).fit(train).predict([rows[i] for i in ids])
        results[name] = {**metrics(rows,pred),"selection_loss":round(selection_loss(rows,pred),4),"alphas":alphas,
                        "by_role":{role:metrics([r for r in rows if r["role"]==role],
                            pred[[i for i,r in enumerate(rows) if r["role"]==role]]) for role in ROLE_CAPS}}
        predictions[name] = pred
        print(name,json.dumps(results[name]),flush=True)
    winner = min(results,key=lambda k:results[k]["selection_loss"])
    features,weight = variants[winner]
    model = ConstrainedPrice(features,tune(rows,features,weight),weight).fit(rows)
    full_predictions = model.predict(enriched)
    oof = {r["player_id"]:float(predictions[winner][i]) for i,r in enumerate(rows)}
    frozen = json.loads((ROOT/"app/config/t90_initial_experiments.json").read_text())
    frozen_rows = frozen["rows"]
    # Accommodate the fixed report's actual player map.
    if not isinstance(frozen_rows,dict):
        frozen_rows = {}
    from sqlalchemy import text
    with engine.connect() as c:
        label_map = dict(c.execute(text("""SELECT q.external_player_id,min(q.classic_initial)
            FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs ir ON ir.id=q.run_id
            WHERE ir.season=:season GROUP BY q.external_player_id"""),{"season":"2026-2027"}).all())
    variant_values={}
    for name,(vf,vw) in variants.items():
        vm=ConstrainedPrice(vf,tune(rows,vf,vw),vw).fit(rows)
        estimates=dict(zip([r["player_id"] for r in enriched],vm.predict(enriched)))
        estimates.update({r["player_id"]:float(predictions[name][i]) for i,r in enumerate(rows)})
        variant_values[name]=estimates
    comparison = []
    for r,projection in zip(enriched,full_predictions):
        pid = r["player_id"]
        old = frozen_rows.get(str(pid),{})
        comparison.append({"id":pid,"name":r["name"],"role":r["role"],
            "reference_initial":label_map.get(pid,old.get("reference_initial")),
            "a":old.get("a"),"b":old.get("b"),
            "c":int(np.rint(oof.get(pid,projection))),
            "variant_prices":{name:int(np.rint(values[pid])) for name,values in variant_values.items()},
            "prediction_kind":"held_out" if pid in oof else "late_entry_projection_not_validated",
            "identity_resolved":bool(r.get("identity_resolved") and r["api_player_id"] is not None),
            "publishable":False,
            "expected_usage":r["trial_expected_usage"],"usage_source":r["usage_source"],
            "market_eur":r["market"]["value_eur"] if r["market"] and r["market"]["eligible"] else None,
            "injury":r["injury"],"availability":r["availability_evidence"],
            "features":r["trial_features"],"quality_source":r["quality_source"],"tactical":r.get("tactical_evidence"),
            "older_senior_minutes":r.get("older_senior_minutes")})
    # Coefficient constraints are also checked by perturbing every production input, role by role.
    checks = 0
    for r in rows:
        base = float(model.predict([r])[0])
        for feature in ("expected_bonus","expected_bonus_memory","expected_bonus_adaptive","healthy_usage"):
            if feature not in features or r["trial_features"][feature] is None:continue
            changed = {**r,"trial_features":{**r["trial_features"],feature:r["trial_features"][feature]+.1}}
            assert model.predict([changed])[0]>=base-1e-9,(r["name"],feature)
            checks += 1
    assert before==protected_fingerprints(),"A/B or active prices changed; do not use this run"
    report = {"model":version,"status":"offline_not_applied","cutoff":cutoff,"prior_season":"2025-2026",
        "players":len(rows),"late_entries_separate":len(enriched)-len(rows),"selected":winner,"variants":results,
        "protected_prices_and_frozen_ab_unchanged":True,
        "bonus_rule":"Expected bonus = 3*expected goals + expected assists; outfield credit effect >=0.05 per expected bonus point, subject to rounding and role caps.","monotonic_checks":checks,
        "identities_unresolved":sum(not r["identity_resolved"] for r in comparison),
        "available_evidence_players":sum(r["usage_source"]=="observed_when_available" for r in enriched),
        "limitations":["One calibration season, no independent league/year validation.",
            f"{len(variants)} exploratory model families compared; selecting the winner adds selection optimism.",
            "Historical medical records were imported retrospectively; actual future recovery is not forecast.",
            "Healthy usage is conditional on observed squad selection; unknown/nonregistered periods are excluded.",
            "Foreign fixture-level availability is incomplete; those players retain an aggregate fallback.",
            "Market values reflect the frozen dated snapshot, not current/live valuations.",
            "Late arrivals are full-model projections, not held-out estimates.",
            "Missing/unresolved identities receive study-only imputed estimates, never publishable game prices."],
        "rows":comparison}
    dest = ROOT/("reports/t90-initial-price-trial-"+("c2" if args.extended else "c")+"-2026-12-07")
    dest.with_suffix(".json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    with dest.with_suffix(".csv").open("w",newline="",encoding="utf-8-sig") as file:
        fields = ["id","name","role","reference_initial","a","b","c","prediction_kind","expected_usage","usage_source","market_eur"]
        writer = csv.DictWriter(file,fieldnames=fields,extrasaction="ignore")
        writer.writeheader();writer.writerows(comparison)
    artifact = {"model":version,"active":False,"features":features,"tail_weight":weight,
                "alpha":model.alpha,"parameters":model.artifact(),"validation":results}
    (ROOT/("reports/t90-initial-trial-"+("c2" if args.extended else "c")+"-model.json")).write_text(json.dumps(artifact,indent=2)+"\n")
    wanted = {6052,2423,2764,4871,5585,5951,6875,7017,7556}
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False),flush=True)
    print(json.dumps([r for r in comparison if r["id"] in wanted],ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
