"""Optional historical/tactical extensions of offline C; no runtime price consumers."""
from app.services.t90_initial_features import FACTORS
from app.services.t90_initial_trial_features import senior_spell, observed_metric

def tactical_advantage(row, spells):
    """Describe fantasy-role advantage, without relabelling or inventing a current formation."""
    role = row["role"]
    if role not in ("D","C"):
        return {"score":0.,"source":"not_applicable","position":None}
    value = row.get("market") or {}
    sub = str(value.get("sub_position") or "").lower()
    offensive_mid = sub in {"left winger","right winger","second striker","centre-forward","attacking midfield"}
    advanced_defender = sub in {"defensive midfield","central midfield","attacking midfield","left midfield","right midfield"}
    # A frozen player profile is descriptive, not an archived match-by-match tactical probability.
    score = .6 if (role=="C" and offensive_mid) or (role=="D" and advanced_defender) else 0. if sub else None
    evidence = []
    if score:
        evidence.append("frozen_profile_position_not_dated_match_role")
    known = [(str((s.get("games") or {}).get("position") or "").lower(),
              float((s.get("games") or {}).get("minutes") or 0)) for s in spells]
    total = sum(m for _,m in known)
    attacking = sum(m for pos,m in known if (role=="C" and pos=="attacker") or (role=="D" and pos in ("midfielder","attacker")))
    if total>=450 and attacking/total>=.5:
        score = max(score or 0.,attacking/total)
        evidence.append("prior_senior_season_provider_position")
    elif total>=450 and role=="D" and all(pos=="defender" for pos,m in known if m>0):
        score = 0. if score is None else score
        evidence.append("prior_senior_season_provider_position")
    return {"score":score,"source":",".join(evidence) or "not_observed",
            "position":value.get("sub_position"),"counts_as_extra_goals":False}

def add_extensions(rows, prior_inputs, older_inputs=None):
    """A second historical season moderates a single good/bad year, not a bespoke player floor."""
    for row in rows:
        pid = row["api_player_id"]
        spells = [s for s in prior_inputs["histories"].get(pid,[])
                  if senior_spell(s,prior_inputs["league_meta"],row["cutoff"])]
        older = [s for s in (older_inputs or {}).get("histories",{}).get(pid,[])
                 if senior_spell(s,(older_inputs or {}).get("league_meta",{}),row["cutoff"])]
        tactical = tactical_advantage(row,spells)
        row["tactical_evidence"] = tactical
        row["trial_features"]["tactical_advantage"] = tactical["score"]
        usage = row["trial_expected_usage"]
        for group,key,name in [("goals","total","expected_goals"),("goals","assists","expected_assists"),
                               ("passes","key","expected_key_passes"),("shots","on","expected_shots_on")]:
            last,last_mins = observed_metric(spells,group,key)
            past,past_mins = observed_metric(older,group,key)
            current = row["trial_features"][name]
            for suffix,weight in (("_memory",.6),("_adaptive",.2 if last_mins>=1800 else .6)):
                if past is not None and past_mins>0 and usage is not None:
                    # Discount the older season; a full recent sample gets less historical inertia.
                    role_prior = {"P":(0,0,0,0),"D":(.025,.025,.5,.1),
                                  "C":(.08,.08,1,.3),"A":(.2,.07,.8,.8)}[row["role"]][
                                      ["expected_goals","expected_assists","expected_key_passes","expected_shots_on"].index(name)]
                    factor = FACTORS.get(row["league_id"],1.)
                    value = ((90*((last or 0)+weight*past)/factor+450*role_prior)/
                             (last_mins+weight*past_mins+450)*38*usage)
                else:
                    value = current
                row["trial_features"][name+suffix] = value
        g,a = row["trial_features"]["expected_goals_memory"],row["trial_features"]["expected_assists_memory"]
        row["trial_features"]["expected_bonus_memory"] = 3*g+a if g is not None and a is not None else None
        g,a = row["trial_features"]["expected_goals_adaptive"],row["trial_features"]["expected_assists_adaptive"]
        row["trial_features"]["expected_bonus_adaptive"] = 3*g+a if g is not None and a is not None else None
        row["older_senior_minutes"] = sum(float((s.get("games") or {}).get("minutes") or 0) for s in older)
    return rows
