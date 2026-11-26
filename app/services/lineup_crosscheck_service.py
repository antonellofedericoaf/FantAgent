"""Read-only editorial comparison. It never clears injuries or selects a starter."""
from datetime import datetime,timezone
from app.services.formation_history_service import same_squad
from app.services.player_identity_service import name_tokens


class LineupCrosscheckService:
    @staticmethod
    def compare(analysis,consensus,now=None):
        now=now or datetime.now(timezone.utc)
        result={'status':'unavailable','generated_at':consensus.get('generated_at'),'differences':[],
                'message':'Nessuna probabile formazione aggiornata per la prossima partita.'}
        try:stamp=datetime.fromisoformat(str(consensus.get('generated_at')).replace('Z','+00:00'))
        except ValueError:return result
        if stamp.tzinfo is None:stamp=stamp.replace(tzinfo=timezone.utc)
        if consensus.get('stale') or not 0<=(now-stamp).total_seconds()<=6*3600:
            result.update(status='outdated',message='Il confronto attende probabili formazioni aggiornate: la pubblicazione disponibile è del '+stamp.date().isoformat()+'.')
            return result
        upcoming=analysis.get('next_match') or {}
        candidates=[]
        for fixture in consensus.get('fixtures',[]):
            if not (same_squad(fixture.get('home_team'),upcoming.get('home_team')) and same_squad(fixture.get('away_team'),upcoming.get('away_team'))):continue
            if fixture.get('kickoff_at') and upcoming.get('kickoff_at'):
                try:
                    def stamp(value):
                        parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
                        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
                    if stamp(fixture['kickoff_at'])!=stamp(upcoming['kickoff_at']):continue
                except ValueError:continue
            candidates.extend(team for team in fixture.get('teams',[]) if same_squad(team.get('team'),analysis['team']))
        if len(candidates)!=1:return result
        editorial=candidates[0]
        if not editorial.get("starters"):return result
        standard={r['player_id'] for r in (analysis.get('lineup') or {}).get('starters',[])}
        recent={r['player_id'] for r in (analysis.get('recent_lineup') or {}).get('starters',[])}
        predictions=analysis.get('predictions',[])
        for player in editorial.get('starters',[]):
            tokens=set(name_tokens(player['player']))
            matches=[r for r in predictions if tokens and (tokens<=set(name_tokens(r['player'])) or set(name_tokens(r['player']))<=tokens)]
            if len(matches)!=1:continue
            row=matches[0]
            if row['player_id'] in standard and row['player_id'] in recent:continue
            sources=[key for key,value in (player.get('source_details') or {}).items() if value.get('status') in {'published','starter','official'}]
            result['differences'].append({'player_id':row['player_id'],'player':row['player'],
                'in_standard':row['player_id'] in standard,'in_recent':row['player_id'] in recent,
                'editorial_status':player.get('confidence') or editorial.get('confidence') or 'editorial',
                'sources':sources,'current_status':row.get('current_status'),
                'statistical_estimate':row.get('starter_probability')})
        result.update(status='compared',message='Confronto con le probabili della stessa partita. Le segnalazioni editoriali sono mostrate separatamente dalla stima statistica.')
        return result
