"""Transparent preseason features. All inputs precede the cutoff; no current-season performances."""
from collections import defaultdict
from datetime import date
import hashlib,json,math
from app.services.t90_initial_inputs import injury_context

ROLE_CAPS={"P":18,"D":32,"C":30,"A":35}
FACTORS={39:1.10,135:1.,140:1.,78:1.,61:1.,88:.9,94:.9,144:.9,203:.9,40:.9,
         136:.8,79:.8,141:.8,62:.8}
FEATURES=["history_missing","minutes_share","starts_share","appearances_share","goals","assists",
          "penalties","key_passes","yellow","red","saves_90","conceded_90","prior_rating",
          "danger_per_90","expected_usage","club_strength","goal_participation","tactical_bonus",
          "age","tackles_90","interceptions_90","history_factor",
          "prior_vt90","prior_vt90_missing"]


def number(value):
    try:
        result=float(value)
        return result if math.isfinite(result) else None
    except (ValueError,TypeError):return None


def feature_hash(features):
    return hashlib.sha256(json.dumps(features,sort_keys=True,allow_nan=False).encode()).hexdigest()


def build_features(targets,inputs,market):
    rows=[]
    for target in targets:
        pid=target["api_player_id"];cutoff=target["cutoff"];role=target["role"]
        spells=[]
        for st in inputs["histories"].get(pid,[]):
            lid=st.get("league",{}).get("id")
            meta=inputs["league_meta"].get(lid,{})
            seasons=[r for r in meta.get("seasons",[]) if r.get("year")==st.get("league",{}).get("season")]
            if len(seasons)!=1 or not seasons[0].get("end") or seasons[0]["end"][:10]>=cutoff:continue
            if meta.get("league",{}).get("type")!="League" or (meta.get("country") or {}).get("name")=="World":continue
            spells.append(st)
        def total(group,key):
            values=[number(s.get(group,{}).get(key)) for s in spells]
            return sum(values) if values and all(v is not None for v in values) else None
        minutes=total("games","minutes");starts=total("games","lineups");apps=total("games","appearences")
        matches=[inputs["team_games"].get((s["league"]["id"],s["team"]["id"])) for s in spells]
        team_matches=max([v for v in matches if v] or [0]) or None
        usage=min(1.,minutes/(90*team_matches)) if minutes is not None and team_matches else None
        if usage is None and minutes is not None and apps:
            usage=min(1.,minutes/(90*apps))  # Explicitly lower-confidence proxy when full schedule is unavailable.
        rated=[s for s in spells if number(s.get("games",{}).get("rating")) is not None]
        rm=sum(number(s["games"].get("minutes")) or 0 for s in rated)
        rating=(6*900+sum(float(s["games"]["rating"])*(number(s["games"].get("minutes")) or 0) for s in rated))/(900+rm) if rated else None
        known_minutes=minutes or 0
        ratio=sum((number(s.get("games",{}).get("minutes")) or 0)*FACTORS.get(s["league"]["id"],.7)
            for s in spells)/known_minutes if known_minutes else None
        relative=ratio/FACTORS.get(target["league_id"],1.) if ratio is not None else None
        f={"history_missing":float(not spells),"minutes_share":usage,
           "starts_share":min(1.,starts/team_matches) if starts is not None and team_matches else None,
           "appearances_share":min(1.,apps/team_matches) if apps is not None and team_matches else None,
           "prior_rating":6+(rating-6)*relative if rating is not None and relative is not None else rating,
           "club_strength":inputs["team_strength"].get((target["league_id"],target["team_id"])),
           "history_factor":relative}
        for group,key,name in [("goals","total","goals"),("goals","assists","assists"),
                              ("penalty","scored","penalties"),("passes","key","key_passes"),
                              ("cards","yellow","yellow"),("cards","red","red")]:
            value=total(group,key)
            f[name]=value*relative if value is not None and relative is not None else value
        for group,key,name in [("goals","saves","saves_90"),("goals","conceded","conceded_90"),
                              ("tackles","total","tackles_90"),("tackles","interceptions","interceptions_90")]:
            value=total(group,key)
            f[name]=value*90/(known_minutes+450) if value is not None else None
        danger=[total("goals","total"),total("goals","assists"),total("passes","key"),total("shots","on")]
        prior={"P":0.,"D":.25,"C":.6,"A":.9}[role]
        f["danger_per_90"]=(90*sum(v*w for v,w in zip(danger,[1.,1.,.25,.15]))+450*prior)/(known_minutes+450)*relative if all(v is not None for v in danger) and relative is not None else None
        # Team goal involvement needs a matching club/period denominator; unavailable remains unknown.
        participations=[]
        for spell in spells:
            gf=inputs.get("team_goals",{}).get((spell["league"]["id"],spell["team"]["id"]))
            g=number(spell.get("goals",{}).get("total"));a=number(spell.get("goals",{}).get("assists"))
            m=number(spell.get("games",{}).get("minutes")) or 0
            if gf and g is not None and a is not None:participations.append(((g+a)/gf,m))
        pm=sum(m for _,m in participations)
        f["goal_participation"]=sum(p*m for p,m in participations)/pm if pm else None
        attempts=(total("penalty","scored") or 0)+(total("penalty","missed") or 0) if spells else None
        f["tactical_bonus"]=min(1.,attempts/5) if attempts is not None else None
        injury=injury_context(inputs["injuries"].get(pid,[]),cutoff)
        f["injured_at_cutoff"]=float(injury["injured_at_cutoff"])
        f["recent_long_return"]=float(injury["recent_long_return"])
        try:f["age"]=(date.fromisoformat(cutoff)-date.fromisoformat(target["profile"]["birth"]["date"][:10])).days/365.25
        except (KeyError,ValueError,TypeError):f["age"]=None
        f["prior_vt90"]=inputs.get("prior_vt90",{}).get(pid)
        f["prior_vt90_missing"]=float(f["prior_vt90"] is None)
        f["expected_usage"]=usage
        confidence="high" if known_minutes>=1800 and team_matches else "medium" if known_minutes>=450 else "low"
        if injury["uncertain"]:confidence="low"
        rows.append({**target,"features":f,"history_minutes":known_minutes,"history_apps":apps,
            "history_scope":inputs.get("history_scope",{}).get(pid,"available_local_spells"),
            "history_competitions":[{"id":s["league"]["id"],"name":s["league"].get("name"),
                "minutes":s.get("games",{}).get("minutes"),"factor":FACTORS.get(s["league"]["id"],.7)} for s in spells],
            "injury":injury,"market":market.get(target["player_id"]),"confidence":confidence,
            "depth_chart":"unknown",
            "depth_chart_source":"estimated_from_previous_minutes_not_archived_preseason_probability"})
    # Estimate competition for minutes without using any quotation labels or current-season matches.
    groups=defaultdict(list)
    for row in rows:
        if row.get("preseason",True):groups[(row["team_id"],row["role"])].append(row)
    for (_,role),group in groups.items():
        ordered=sorted(group,key=lambda r:(-(r["features"]["starts_share"] or r["features"]["minutes_share"] or 0),r["player_id"]))
        slots={"P":1,"D":4,"C":3,"A":3}[role]
        for rank,row in enumerate(ordered,1):
            historical=row["features"]["minutes_share"]
            if historical is None:
                row["features"]["expected_usage"]=None
                row["depth_chart"]="unknown"
                continue
            hierarchy=1. if rank<=slots else .45 if rank<=slots+2 else .1
            if rank<=slots and historical<.6:hierarchy=.8
            expected=.6*historical+.4*hierarchy
            # Keep healthy usage as a model input. Availability is applied once, after valuation.
            row["features"]["expected_usage"]=expected
            factor=.8 if row["injury"]["injured_at_cutoff"] else .9 if row["injury"]["recent_long_return"] else 1.
            row["features"]["available_usage"]=expected*factor
            row["depth_chart"]="starter" if hierarchy==1 else "rotation" if hierarchy==.8 else "reserve"
    # Optional market adjustment is modest and compares like ages/roles; never a direct euro->credit conversion.
    for row in rows:
        value=row["market"]
        peers=[r["market"]["value_eur"] for r in rows if r["role"]==row["role"] and r["market"] and r["market"]["eligible"]
               and r["features"]["age"] is not None and row["features"]["age"] is not None
               and abs(r["features"]["age"]-row["features"]["age"])<=3]
        if value and value["eligible"] and len(peers)>=10:
            value["peer_percentile"]=(sum(v<value["value_eur"] for v in peers)+.5*sum(v==value["value_eur"] for v in peers))/len(peers)
            row["market_adjustment"]=(value["peer_percentile"]-.5)*.10
        else:row["market_adjustment"]=0.
        row["input_hash"]=feature_hash(row["features"])
    return rows

def availability_adjustment(row,value):
    """Conservative disclosed scenarios; absence cannot increase the otherwise identical price."""
    factor=.8 if row["injury"]["injured_at_cutoff"] else .9 if row["injury"]["recent_long_return"] else 1.
    return 1+(value-1)*math.sqrt(factor)
