"""Persistent SofaScore suggestions; this module never changes a rating."""
from app.normalization.player_names import TRANSLITERATION
import json,re,unicodedata
from datetime import datetime
from sqlalchemy import text
from app.normalization.team_names import same_team


def normalized_name(value):
    value=''.join(c for c in unicodedata.normalize('NFKD',value.translate(TRANSLITERATION).casefold()) if not unicodedata.combining(c))
    # Unicode punctuation and hyphenated surnames must compare consistently.
    return sorted(re.findall(r"[^\W_]+",value,flags=re.UNICODE))


# Explicit name pairs supplied by the admin, never general nickname guesses.
NAME_EQUIVALENTS=(('Álex Jiménez','Jimenez Alejandro'),('Pedro Gonçalves','Pote'),('Zé Pedro','Pedro Jose'))
NAME_ALIAS_KEYS={tuple(normalized_name(name)):tuple(normalized_name(names[0])) for names in NAME_EQUIVALENTS for name in names}


def alias_key(name):
    key=tuple(normalized_name(name))
    return NAME_ALIAS_KEYS.get(key,key)


def compatible_initials(first,second):
    """Match initials only alongside an exact full name component, uniquely per fixture."""
    def short_matches(short,long):
        if not any(len(part)==1 for part in short) or len(short)>len(long):return False
        if not any(len(part)>=4 and part in long for part in short):return False
        def consume(parts,remaining):
            if not parts:return True
            token=parts[0]
            return any((token==word or len(token)==1 and word.startswith(token)) and consume(parts[1:],remaining[:i]+remaining[i+1:]) for i,word in enumerate(remaining))
        return consume(sorted(short,key=lambda part:(len(part)==1,part)),list(long))
    return short_matches(first,second) or short_matches(second,first)


class Vt90DraftStore:
    def local_players(self,c,season):
        return list(c.execute(text("""SELECT DISTINCT m.id AS match_id,m.date,m.home_team,m.away_team,
            p.id AS player_id,p.name AS player,v.context->>'team' AS team
            FROM matches m JOIN appearances a ON a.match_id=m.id
            LEFT JOIN vt90_ratings v ON v.appearance_id=a.id
            JOIN players p ON p.id=COALESCE((v.context->>'player_id')::int,a.player_id)
            WHERE m.football_season=:season AND a.source='api_football' AND a.minutes>0"""),{'season':season}).mappings())

    @staticmethod
    def resolve(fixture,fact,players,fixture_links,player_links):
        date=datetime.fromisoformat(fixture['date']).strftime('%d.%m.%y')
        rows=[p for p in players if p['date']==date and same_team(p['home_team'],fixture['home']) and same_team(p['away_team'],fixture['away'])]
        match_ids={p['match_id'] for p in rows}
        linked=fixture_links.get(fixture['event_id'])
        match_id=linked if linked in match_ids else next(iter(match_ids)) if len(match_ids)==1 else None
        candidates=[p for p in rows if p['match_id']==match_id and (not p['team'] or same_team(p['team'],fact['team']))]
        linked_player=player_links.get(fact['source_player_id'])
        eligible={p['player_id'] for p in candidates}
        if linked_player in eligible:return match_id,linked_player,'confirmed_identity'
        source_tokens=normalized_name(fact['player_name'])
        ids={p['player_id'] for p in candidates if normalized_name(p['player'])==source_tokens}
        if len(ids)==1:return match_id,next(iter(ids)),'exact_candidate'
        if ids:return match_id,None,'needs_review'
        alias_ids={p['player_id'] for p in candidates if alias_key(p['player'])==alias_key(fact['player_name'])}
        if len(alias_ids)==1:return match_id,next(iter(alias_ids)),'alias_candidate'
        if alias_ids:return match_id,None,'needs_review'
        initial_ids={p['player_id'] for p in candidates if compatible_initials(normalized_name(p['player']),source_tokens)}
        if len(initial_ids)==1:return match_id,next(iter(initial_ids)),'initial_candidate'
        if initial_ids:return match_id,None,'needs_review'
        # A shortened surname or omitted middle name is still only a proposal.
        # Never use fuzzy spelling or choose between multiple eligible players.
        source_set=set(source_tokens)
        source_last=normalized_name(fact['player_name'].split()[-1]) if source_tokens else []
        def shortened(player):
            tokens=normalized_name(player['player']);parts=set(tokens)
            if len(tokens)==1:
                return len(tokens[0])>=4 and tokens==source_last
            return len(parts & source_set)>=2 and (parts<=source_set or source_set<=parts)
        ids={p['player_id'] for p in candidates if shortened(p)}
        return match_id,next(iter(ids)) if len(ids)==1 else None,'short_name_candidate' if len(ids)==1 else 'needs_review'

    def unavailable_players(self,c,season):
        return list(c.execute(text("""SELECT DISTINCT m.id AS match_id,m.date,m.home_team,m.away_team,
            p.id AS player_id,p.name AS player,v.context->>'team' AS team
            FROM matches m JOIN appearances a ON a.match_id=m.id
            LEFT JOIN vt90_ratings v ON v.appearance_id=a.id
            JOIN players p ON p.id=COALESCE((v.context->>'player_id')::int,a.player_id)
            WHERE m.football_season=:season AND a.source='api_football' AND a.minutes IS NULL AND p.status='ACTIVE'"""),{'season':season}).mappings())

    def annotate_unresolved(self,c,season,rows):
        unresolved=[row for row in rows if row['status']=='pending' and not row['id_giocatore']]
        if not unresolved:return
        unavailable=self.unavailable_players(c,season)
        names={row['player_id']:row['player'] for row in unavailable}
        for row in unresolved:
            fixture={'event_id':row['source_event_id'],'home':row['source_home'],'away':row['source_away'],'date':row['source_date'].isoformat()}
            fact={'source_player_id':row['source_player_id'],'player_name':row['source_player_name'],'team':row['source_team']}
            _,player,_=self.resolve(fixture,fact,unavailable,{}, {})
            if player is not None:
                row['unavailable_player_name']=names[player]
                row['association_note']=names[player]+': minuti giocati API-Football non disponibili per questa partita. Episodio non applicato.'

    def reconcile_pending(self,c,season,source_player_id=None):
        """Refresh derived candidates from current names and confirmed ID links, without HTTP."""
        players=self.local_players(c,season)
        fixture_links=dict(c.execute(text('SELECT source_event_id,match_id FROM vt90_sofa_fixture_links')).all())
        player_links=dict(c.execute(text('SELECT source_player_id,player_id FROM vt90_sofa_player_links')).all())
        from app.services.sofascore_advanced_service import SofascoreAdvancedService
        SofascoreAdvancedService.reconcile(c,season,players,fixture_links,player_links,source_player_id)
        rows=c.execute(text("SELECT * FROM vt90_review_drafts WHERE season=:season AND status='pending' AND manual_event_id IS NULL AND (:player IS NULL OR source_player_id=:player) ORDER BY id"),{'season':season,'player':source_player_id}).mappings().all()
        updated=[]
        for row in rows:
            fixture={'event_id':row['source_event_id'],'home':row['source_home'],'away':row['source_away'],'date':row['source_date'].isoformat()}
            fact={'source_player_id':row['source_player_id'],'player_name':row['source_player_name'],'team':row['source_team']}
            match,player,mapping=self.resolve(fixture,fact,players,fixture_links,player_links)
            if match is None or player is None:continue
            if (row['id_partita'],row['id_giocatore'],row['mapping_status'])==(match,player,mapping):continue
            changed=c.execute(text("UPDATE vt90_review_drafts SET id_partita=:match,id_giocatore=:player,mapping_status=:mapping,revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=:id AND status='pending' AND revision=:revision RETURNING id"),{'match':match,'player':player,'mapping':mapping,'id':row['id'],'revision':row['revision']}).scalar()
            if changed:updated.append({'id':changed,'name':row['source_player_name'],'player_id':player,'mapping':mapping})
        return updated

    def persist_fixture(self,c,season,round_number,fixture):
        from app.analysis.vt90_import_policy import normalize_fixture
        fixture=normalize_fixture(fixture)
        players=self.local_players(c,season)
        fixture_links=dict(c.execute(text('SELECT source_event_id,match_id FROM vt90_sofa_fixture_links')).all())
        player_links=dict(c.execute(text('SELECT source_player_id,player_id FROM vt90_sofa_player_links')).all())
        from app.services.sofascore_advanced_service import SofascoreAdvancedService
        SofascoreAdvancedService.persist_fixture(c,season,fixture,players,fixture_links,player_links)
        keys=[];created=0
        for fact in fixture['facts']:
            key=f"sofa:{fixture['event_id']}:{fact['source_player_id']}:{fact['stat_key']}:{fact['occurrence']}";keys.append(key)
            match_id,player_id,mapping=self.resolve(fixture,fact,players,fixture_links,player_links)
            details={'stat_key':fact['stat_key'],'value':fact['raw_count'],'occurrence':fact['occurrence'],'warnings':fact['warnings'],'penalty':fact['penalty']}
            params={'key':key,'season':season,'round':round_number,'event':fixture['event_id'],'player':fact['source_player_id'],'name':fact['player_name'],
                'team':fact['team'],'home':fixture['home'],'away':fixture['away'],'date':fixture['date'],'stat':fact['stat_key'],'occurrence':fact['occurrence'],'count':fact['raw_count'],
                'code':fact['code'],'match_id':match_id,'player_id':player_id,'mapping':mapping,'details':json.dumps(details,ensure_ascii=False)}
            result=c.execute(text("""INSERT INTO vt90_review_drafts AS d(source_key,season,round_number,source_event_id,source_player_id,source_player_name,source_team,source_home,source_away,source_date,
                stat_key,occurrence,raw_count,suggested_code,id_partita,id_giocatore,mapping_status,raw_details)
                VALUES(:key,:season,:round,:event,:player,:name,:team,:home,:away,CAST(:date AS DATE),:stat,:occurrence,:count,:code,:match_id,:player_id,:mapping,CAST(:details AS JSONB))
                ON CONFLICT(source_key) DO UPDATE SET raw_count=EXCLUDED.raw_count,suggested_code=EXCLUDED.suggested_code,
                raw_details=EXCLUDED.raw_details,mapping_status=EXCLUDED.mapping_status,
                source_changed=d.source_changed OR (d.status='approved' AND d.raw_details IS DISTINCT FROM EXCLUDED.raw_details),
                id_partita=CASE WHEN d.status='approved' THEN d.id_partita ELSE EXCLUDED.id_partita END,
                id_giocatore=CASE WHEN d.status='approved' THEN d.id_giocatore ELSE EXCLUDED.id_giocatore END,
                revision=d.revision+CASE WHEN d.raw_details IS DISTINCT FROM EXCLUDED.raw_details OR d.id_partita IS DISTINCT FROM EXCLUDED.id_partita OR d.id_giocatore IS DISTINCT FROM EXCLUDED.id_giocatore THEN 1 ELSE 0 END,
                status=CASE WHEN d.status='withdrawn' THEN 'pending' ELSE d.status END,updated_at=CURRENT_TIMESTAMP
                RETURNING (xmax=0) AS inserted"""),params).scalar_one()
            created+=int(result)
        c.execute(text("""UPDATE vt90_review_drafts SET status=CASE WHEN status='pending' THEN 'withdrawn' ELSE status END,
            source_changed=CASE WHEN status='approved' THEN TRUE ELSE source_changed END,revision=revision+1,updated_at=CURRENT_TIMESTAMP
            WHERE source_event_id=:event AND (source_player_id::text||':'||stat_key)=ANY(:coverage) AND NOT(source_key=ANY(:keys)) AND (status='pending' OR (status='approved' AND NOT source_changed))"""),{'event':fixture['event_id'],'keys':keys,'coverage':fixture.get('coverage',[])})
        return {'new':created,'signals':len(keys)}
