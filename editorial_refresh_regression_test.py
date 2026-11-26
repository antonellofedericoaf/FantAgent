"""Offline regressions for live publisher markup and calendar-scoped refresh."""
import json
from unittest.mock import Mock
from bs4 import BeautifulSoup
from probable_lineup_consensus_reliability_test import service, source, calendar, team, NOW, inter
from app.services.probable_editorial_parsers import publication_timestamp, parse_gazzetta, parse_fantacalcio


def test_kickoff_time_is_never_used_as_publication():
    html='<article><time datetime="2026-11-21T14:00:00Z"></time></article>'
    assert publication_timestamp(BeautifulSoup(html,'html.parser'),'sosfanta') is None
    html += '<meta property="article:modified_time" content="2026-11-17T14:00:00Z">'
    assert publication_timestamp(BeautifulSoup(html,'html.parser'),'sosfanta')=='2026-11-17T14:00:00Z'


def test_gazzetta_published_update_uses_rome_timezone():
    html='<div class="box-championship__header"><h3>12° Giornata / Aggiornato: 17 novembre 2026, ore 20:41</h3></div>'
    assert publication_timestamp(BeautifulSoup(html,'html.parser'),'gazzetta')=='2026-11-17T20:41:00+01:00'


def test_gazzetta_reads_observed_xi_in_order_and_not_bench():
    html='<div class="bck-box-match-details"><div class="lastUpdate">17 novembre 2026, ore 17:36</div>'
    for side,name in [('home','Inter'),('away','Milan')]:
        html+=f'<div class="details-team is--{side}"><a class="details-team__name">{name}</a></div><p>Modulo: 3-5-2</p>'
        html+=f'<div class="lineup-team is--{side}"><ul class="lineup-team__lineup-list">'+''.join(f'<li><span class="lineup-team__name">{name} Player {i}</span></li>' for i in range(11))+'</ul><div class="bench">Bench Person</div></div>'
    rows=parse_gazzetta(html+'</div>')
    assert len(rows)==1 and rows[0]['home_team']=='Inter'
    assert rows[0]['teams'][0]['formation']=='3-5-2'
    assert [p['player'] for p in rows[0]['teams'][0]['starters']]==[f'Inter Player {i}' for i in range(11)]


def test_fantacalcio_uses_starting_card_not_reverse_pitch_order():
    html='<li class="match-item"><div class="match-pill"><div class="team-home"><a class="team-name">Inter</a></div><div class="team-away"><a class="team-name">Milan</a></div></div>'
    for name in ['Inter','Milan']:
        html+=f'<div class="team-card"><header><h3 class="team-name">{name}</h3><div class="team-formation">3-5-2</div></header><ul class="player-list starters">'
        html+=''.join(f'<li class="player-item"><a class="player-name">{name} Player {i}</a><div aria-valuenow="80"></div></li>' for i in range(11))+'</ul><div class="player-name">Bench Person</div></div>'
    row=parse_fantacalcio(html+'</li>')[0]
    assert row['teams'][0]['starters'][0]=={'player':'Inter Player 0','status':'starter','published_probability':80}
    assert len(row['teams'][0]['starters'])==11


def test_calendar_discards_archival_provider_and_prefers_active_provider(service):
    rows=[calendar(10,source='api_football'),calendar(11,source='sofascore'),calendar(12,source='diretta')]
    result=service.build_consensus({'sky':source()},fixtures=rows)
    assert len(result['fixtures'])==1 and result['fixtures'][0]['match_ids']==[10]


def test_unmatched_source_has_no_data_and_pending_status_for_fixture(service):
    wrong=source('gazzetta');wrong['fixtures'][0]['away_team']='Roma'
    result=service.build_consensus({'sky':source(),'gazzetta':wrong})
    statuses=result['fixtures'][0]['source_availability']
    assert statuses['sky']['status']=='available'
    assert statuses['gazzetta']['status']=='pending' and statuses['gazzetta']['url'] is None
    assert all('gazzetta' not in p['source_details'] for p in inter(result)['starters'])


def test_old_individual_card_does_not_inherit_fresh_page_timestamp(service):
    record=source();record['fixtures'][0]['published_at']='2026-11-01T12:00:00Z'
    result=service.build_consensus({'sky':record})
    assert not inter(result)['starters']
    assert result['fixtures'][0]['source_availability']['sky']['status']=='pending'


def test_checked_sources_without_current_xi_replace_old_cache_and_archive_it(service):
    old={'generated_at':'2026-10-09T12:00:00Z','fixtures':[{'fixture':'Old match'}]}
    service.CACHE_PATH.write_text(json.dumps(old))
    service.SOURCES={'sky':{'label':'Sky','url':'https://example.test'}}
    service._fetch=Mock(return_value=source(published_at='2026-11-01T12:00:00Z'))
    result=service.refresh()
    assert result['refresh_status']=='checked_no_current_lineups'
    assert result['generated_at']==NOW.isoformat()
    assert result['fixtures'][0]['home_team']=='Inter'
    assert not inter(result)['starters']
    assert len(list(service.SNAPSHOT_DIR.glob('probable-lineups-archive-*.json')))==1
    assert service.get_cached()['generated_at']==NOW.isoformat()


def test_analysis_crosscheck_rejects_same_pair_on_different_kickoff():
    from app.services.lineup_crosscheck_service import LineupCrosscheckService
    analysis={'team':'Inter','next_match':{'home_team':'Inter','away_team':'Milan','kickoff_at':'2026-11-17T12:00:00Z'}}
    payload={'generated_at':NOW.isoformat(),'fixtures':[calendar(kickoff_at='2026-11-18T12:00:00Z',teams=[team()])]}
    assert LineupCrosscheckService.compare(analysis,payload,NOW)['status']=='unavailable'
