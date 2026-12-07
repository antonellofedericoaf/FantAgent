"""Train an isolated initial-price trial; price labels never enter prediction features."""
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"))
from analyze_t90_initial_prices import load_rows,Ridge,fold,metrics,selection_loss,price_fingerprints
from app.services.t90_initial_inputs import initial_targets,local_prior_inputs
from app.services.t90_initial_features import build_features,FEATURES,ROLE_CAPS,feature_hash,availability_adjustment
from app.services.t90_market_value_service import lookup_values,SOURCE_URL

MODEL="t90-initial-preview-0.1"
BASE=["history_missing","minutes_share","starts_share","appearances_share","goals","assists",
      "penalties","key_passes","yellow","red","saves_90","conceded_90","prior_rating",
      "prior_vt90","prior_vt90_missing"]


def adjusted(rows,values,use_market):
    return np.asarray([min(ROLE_CAPS[r["role"]],max(1,availability_adjustment(r,float(v)*(1+r["market_adjustment"] if use_market else 1))))
                       for r,v in zip(rows,values)])


def tune(rows,features,use_market):
    scores=[]
    for alpha in (1.,10.,100.):
        pred=np.zeros(len(rows))
        for inner in range(3):
            train=[r for r in rows if fold(r,3,"inner")!=inner]
            ids=[i for i,r in enumerate(rows) if fold(r,3,"inner")==inner]
            test=[rows[i] for i in ids]
            pred[ids]=adjusted(test,Ridge(features,alpha).fit(train).predict(test),use_market)
        scores.append((selection_loss(rows,pred),alpha))
    return min(scores)[1]


def main():
    before=price_fingerprints()
    labels,audit=load_rows()
    targets,cutoff=initial_targets("serie-a","2026-2027")
    inputs=local_prior_inputs(targets,2025)
    market=lookup_values(targets,cutoff)
    enriched=build_features(targets,inputs,market)
    byid={r["player_id"]:r for r in enriched}
    rows=[{**byid[l["id"]],"id":l["id"],"initial":l["initial"],"current":l["current"],
           "group":l["group"]} for l in labels if l["id"] in byid]
    variants={"history":(BASE,False),"four_signals":(FEATURES,False),"four_signals_market":(FEATURES,True)}
    results={};predictions={}
    for name,(features,use_market) in variants.items():
        pred=np.zeros(len(rows));alphas=[]
        for outer in range(5):
            train=[r for r in rows if fold(r,5,"outer")!=outer]
            ids=[i for i,r in enumerate(rows) if fold(r,5,"outer")==outer]
            test=[rows[i] for i in ids]
            alpha=tune(train,features,use_market);alphas.append(alpha)
            pred[ids]=adjusted(test,Ridge(features,alpha).fit(train).predict(test),use_market)
        results[name]={**metrics(rows,pred),"selection_loss":round(selection_loss(rows,pred),4),"alphas":alphas}
        predictions[name]=pred
        print(name,json.dumps(results[name]),flush=True)
    winner=min(results,key=lambda key:results[key]["selection_loss"])
    features,use_market=variants[winner]
    model=Ridge(features,tune(rows,features,use_market)).fit(rows)
    artifact={"model":MODEL,"calibration_season":"2026-2027","calibration_league":135,
        "features":features,"coefficients":model.coefficients(),
        "impute":{role:{f:model.impute[(role,f)] for f in features} for role in ROLE_CAPS},
        "use_market":use_market,"role_caps":ROLE_CAPS,"validation":results,
        "winner":winner,"oof":{str(r["player_id"]):{"input_hash":r["input_hash"],
            "prediction":float(predictions[winner][i])} for i,r in enumerate(rows)}}
    dest=ROOT/"app/config/t90_initial_price_model.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(artifact,indent=2,ensure_ascii=False)+"\n")
    after=price_fingerprints()
    assert before==after,"Current/imported prices changed during study"
    report={"model":MODEL,"status":"trial_only","current_prices_unchanged":True,
        "players":len(rows),"role_caps":ROLE_CAPS,"validation":results,"selected":winner,
        "market_matched":len(market),"market_eligible":sum(v["eligible"] for v in market.values()),
        "market_source":SOURCE_URL,"market_snapshot":"Historical dated values; source paused in June 2026",
        "with_prior_history":sum(not r["features"]["history_missing"] for r in rows),
        "injured_at_cutoff":sum(r["injury"]["injured_at_cutoff"] for r in rows),
        "recent_long_return":sum(r["injury"]["recent_long_return"] for r in rows),
        "examples":[{"name":r["name"],"id":r["player_id"],"initial_imported":r["initial"],
            "initial_trial_oof":int(np.rint(predictions[winner][i])),"market":r["market"],
            "injury":r["injury"],"confidence":r["confidence"]}
            for i,r in enumerate(rows) if r["player_id"] in {133,2788,5589,6052,7523,5995,5585,2764,6875}],
        "limitations":["One calibration season; no independent country/year holdout.",
            "Family selection is exploratory; outer folds estimate each candidate, not an independently selected final family.",
            "Preseason hierarchy is a proxy, not an archived probability.",
            "Injury periods are reconstructed retrospectively; actual future recovery duration is never a prognosis.",
            "Market values require exact name/DOB match and a dated valuation <= cutoff.",
            "Initial trial prices do not replace current prices or update any game roster."]}
    (ROOT/"reports/t90-initial-price-trial-2026-12-07.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="examples"},ensure_ascii=False),flush=True)


if __name__=="__main__":main()
