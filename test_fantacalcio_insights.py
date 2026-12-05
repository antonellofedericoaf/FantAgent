from copy import deepcopy
from unittest.mock import MagicMock,patch
import pytest
from app.services.fantacalcio_insights_service import FantacalcioInsightsService,explain_value,select_eleven,percentile
from app.services.fantacalcio_service import FantacalcioService

def cohort():
    rows=[];quotes=[]
    roles={'p':'PORTIERE','d':'DIFENSORE','c':'CENTROCAMPISTA','a':'ATTACCANTE'}
    pid=0
    for role,vt_role in roles.items():
        for i in range(16):
            pid+=1
            quotes.append({'player_id':pid,'external_player_id':pid,'player_name':f'Giocatore {pid}',
                           'team_code':'INT','classic_role':role,'classic_initial':16-i,'classic_current':17-i})
            for match in range(8):
                rows.append({'id':pid*100+match,'match_id':match,'minutes':90,'played':True,
                    'player_id':pid,'vt90':5.5+i*.1+((.3 if i%2 else -.3) if match>=5 else 0),
                    'vt_role':vt_role,'name':f'Giocatore {pid}','coverage':1,
                    'context':{'team':'Inter'},'kickoff_at':f'2026-09-{match+1:02d}T18:00:00Z','date':f'{match+1:02d}.09.26'})
    return rows,quotes

def build(rows,quotes,visible=None):
    engine=MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.mappings.return_value.__iter__.return_value=iter(rows)
    with patch('app.services.vt90_service.Vt90Service.version',return_value='v'):
        return FantacalcioInsightsService(engine).build('2026-2027',quotes,visible)

def test_all_comparisons_have_eleven_unique_players_and_opposite_signed_groups():
    rows,quotes=cohort();result=build(rows,quotes)
    for kind in ['price','trend','absolute']:
        for side,line in result[kind].items():
            assert line['status']=='ready'
            players=line['players']
            assert len(players)==11 and len({r['player_id'] for r in players})==11
            assert line['formation']=='3-4-3'
            assert {role:sum(r['role']==role for r in players) for role in ['p','d','c','a']}=={'p':1,'d':3,'c':4,'a':3}
            assert all(r['rated_matches']>=6 and r['minutes']>=450 and r['average_minutes']>=60 for r in players)
            if kind!='absolute':
                metric='price_gap' if kind=='price' else 'trend'
                assert all(r[metric]>0 if side=='best' else r[metric]<0 for r in players)
        if kind!='absolute':
            assert not ({r['player_id'] for r in result[kind]['best']['players']}&{r['player_id'] for r in result[kind]['worst']['players']})

def test_absolute_eleven_is_independent_of_prices():
    rows,quotes=cohort()
    before=build(rows,quotes)
    other=deepcopy(quotes)
    for q in other:q['classic_initial']=1000-q['classic_initial'];q['classic_current']=1
    after=build(rows,other)
    for side in ['best','worst']:
        assert [r['player_id'] for r in before['absolute'][side]['players']]==[r['player_id'] for r in after['absolute'][side]['players']]

def test_one_game_low_minutes_and_sparse_voted_sample_are_excluded():
    rows,quotes=cohort()
    rows=[r for r in rows if r['player_id']!=1 or r['match_id']==0]
    for r in rows:
        if r['player_id']==2:r['minutes']=20
        if r['player_id']==3 and r['match_id']>=5:r['vt90']=None
    result=build(rows,quotes)
    for kind in ['price','trend','absolute']:
        for line in result[kind].values():assert all(r['player_id'] not in {1,2,3} for r in line['players'])
    assert result['eligible_count']==61

def test_preview_does_not_expose_unavailable_players():
    rows,quotes=cohort();result=build(rows,quotes,set(range(1,8)))
    assert result['eligible_count']==7
    assert result['absolute']['best']['status']=='insufficient_eligible_players'
    for kind in ['price','trend','absolute']:
        for line in result[kind].values():assert all(r['external_player_id'] in set(range(1,8)) for r in line['players'])

def test_absolute_includes_eligible_players_missing_from_quotation_list():
    rows,quotes=cohort();result=build(rows,quotes[:16])
    assert result['absolute']['best']['status']=='ready'
    assert any(r['external_player_id'] is None for r in result['absolute']['best']['players'])

def test_tied_rank_is_neutral_and_insufficient_roles_are_not_fabricated():
    assert percentile(10,[10]*8)==.5
    assert select_eleven([], 'vt90_mean')['players']==[]

@pytest.mark.parametrize('price',[1,10,40])
@pytest.mark.parametrize('fc_rating',[None,5.4,7.2])
def test_explanation_reproduces_unchanged_heuristic_and_does_not_invent_future_qa(price,fc_rating):
    service=FantacalcioService()
    q={'classic_current':price,'classic_initial':price-1,'classic_role':'c'}
    fc={'average_rating':fc_rating,'fantasy_average':7.1,'appearances':8}
    metrics={'recent_starter_rate':.8,'average_rating':6.4,'appearances':9,'goals':2,'assists':3,'vt90':7.9,'minutes':700}
    row={**q,'fantacalcio_stats':fc,'system_metrics':metrics,**service._assessment(q,fc,metrics)}
    explained=explain_value(row)
    assert explained['reconstructed_deal_score']==row['deal_score']
    assert explained['future_numeric_qa'] is None
    assert explained['vt90_role_in_score']=='comparison_only'

def test_forecast_does_not_mutate_shared_canonical_cache():
    row={'external_player_id':1,'player_id':1,'classic_current':5,'classic_role':'c','system_metrics':{}}
    canonical={'rows':[row]}
    with patch.object(FantacalcioService,'_quotation_dataset',return_value=([],[])):
        selected=FantacalcioService().forecast('2026-2027',1,canonical)
    assert selected is not row and 'quotation_history' not in row
    assert selected['value_explanation']['future_numeric_qa'] is None



def test_absolute_worst_selects_lowest_season_means_in_each_fixed_role():
    rows,quotes=cohort();result=build(rows,quotes)
    best=result['absolute']['best'];worst=result['absolute']['worst']
    assert worst['status']=='ready' and worst['formation']=='3-4-3'
    assert not ({r['player_id'] for r in best['players']}&{r['player_id'] for r in worst['players']})
    for role in ['p','d','c','a']:
        assert max(r['vt90_mean'] for r in worst['players'] if r['role']==role)<min(r['vt90_mean'] for r in best['players'] if r['role']==role)


def test_insufficient_midfielders_cannot_fall_back_to_another_formation():
    players=[{'player_id':i,'role':role,'vt90_mean':6.,'minutes':900,'rated_matches':10}
             for i,role in enumerate(['p']+['d']*5+['c']*3+['a']*3)]
    result=select_eleven(players,'vt90_mean')
    assert result['status']=='insufficient_eligible_players' and result['players']==[]
