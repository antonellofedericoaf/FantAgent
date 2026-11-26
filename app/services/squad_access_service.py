"""Basic trials apply to successful actions, independent of roster deletion."""
from app.services.entitlement_service import EntitlementService as E


def response(user,result):
    return {**result,'squad_entitlements':E.account(user)}


def evaluate(user,compute):
    with E.operation(user,'squad_evaluate'):
        result=compute()
        if not E.is_premium(user):
            result['benchmark']=None
            proposals=result.get('multi_change_suggestions') or []
            result['multi_change_suggestions']=[]
            if proposals:
                with E.operation(user,'squad_advice',optional=True) as allowed:
                    result['multi_change_suggestions']=proposals[:1] if allowed else []
            result['suggestions']=[]
    return response(user,result)


def player_view(user,row):
    if E.is_premium(user):return row
    return {key:row.get(key) for key in ('external_player_id','player_id','player_name','team_code','classic_role','classic_current','serie_a_eligible','serie_a_reason')} | {'quality_score':None,'components':{},'season_history':[]}


def saved_view(user,result):
    if E.is_premium(user):return result
    return {**result,'players':[{**member,'player':player_view(user,member['player']) if member.get('player') else None} for member in result.get('players',[])]}
