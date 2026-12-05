"""Canonical football identities; source IDs stay independent from internal IDs."""
from app.normalization.player_names import TRANSLITERATION
import re
import unicodedata
from collections import Counter,defaultdict
from sqlalchemy import text
from app.database.connection import engine as default_engine


def name_tokens(value):
    plain="".join(c for c in unicodedata.normalize("NFKD",(value or "").translate(TRANSLITERATION)).casefold() if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+",plain)


def resolve_player_id(db, player_id):
    current=int(player_id);seen=set()
    for _ in range(32):
        if current in seen:raise ValueError("Collegamento identita calciatore non valido.")
        seen.add(current)
        target=db.execute(text("SELECT target_player_id FROM player_merges WHERE source_player_id=:id"),{"id":current}).scalar()
        if target is None:return current
        current=int(target)
    raise ValueError("Catena identita calciatore troppo lunga.")


def match_strength(profile,name,same_club=False):
    candidate=name_tokens(name)
    first=name_tokens(profile.get("firstname"));last=name_tokens(profile.get("lastname"))
    if first and last:
        if Counter(candidate)==Counter(first+last):return 3
        remainder=Counter(candidate)-Counter(last)
        if Counter(last)<=Counter(candidate) and all(len(t)>1 for t in candidate):
            given=list(remainder.elements())
            if given and Counter(given)==Counter(first[:len(given)]):return 2
        if same_club and len(candidate)>=2 and Counter(first)<=Counter(candidate):
            extra=Counter(candidate)-Counter(first)
            if extra and extra<=Counter(last) and last[-1] in extra:return 1
        if same_club and first and last and len(first[0])>1 and all(len(t)>1 for t in candidate):
            tokens=Counter(candidate)
            if len(first)>=2 and tokens==Counter(first):return 1
            anchor=Counter([first[0],last[0]])
            if len(candidate)>=2 and anchor<=tokens and tokens<=Counter(first+last):return 1
    if same_club and len(candidate)>=2 and all(len(token)>1 for token in candidate) and first and last:
        short=name_tokens(profile.get("name"))
        initials={token for token in short if len(token)==1}
        if last[-1] in candidate and Counter(candidate)<=Counter(first+last):
            if set(candidate).intersection(first) or any(token[0] in initials for token in candidate if token!=last[-1]):
                return 1
    if same_club and len(candidate)>=2 and all(len(token)>1 for token in candidate):
        given=set(candidate).intersection(first)
        family=set(candidate).intersection(token for token in last if len(token)>=4)
        if given and family and Counter(candidate)<=Counter(first+last):return 1
        remaining=[token for token in candidate if token not in first]
        if given and remaining and "".join(remaining)=="".join(last):return 1
    full=name_tokens(profile.get("name"))
    if len(full)>=2 and all(len(t)>1 for t in full) and Counter(full)==Counter(candidate):return 3
    return 0


class PlayerIdentityService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    def preview(self):
        with self.engine.connect() as c:
            players=[dict(r) for r in c.execute(text("SELECT id,name,team_id,status,external_source,external_id,position FROM players WHERE status IS DISTINCT FROM 'MERGED' ORDER BY id")).mappings()]
            identities=[dict(r) for r in c.execute(text("SELECT player_id,source,external_id FROM player_external_identities")).mappings()]
            profiles={}
            for row in c.execute(text("SELECT external_player_id,local_player_id,payload FROM api_football_datasets WHERE kind='player_profile' ORDER BY imported_at,id")).mappings():
                profiles[str(row['external_player_id'])]=dict(row)
            appearances=[dict(r) for r in c.execute(text("SELECT a.player_id,a.match_id,a.minutes,a.starter,a.source FROM appearances a JOIN players p ON p.id=a.player_id WHERE p.status IS DISTINCT FROM 'MERGED' AND a.source IN ('diretta','api_football')")).mappings()]
        return self.plan(players,identities,profiles,appearances)

    @staticmethod
    def plan(players,identities,profiles,appearances=None):
        from app.services.identity_match_evidence import initial_and_full_name,index_appearances,matching_appearances
        appearance_index=index_appearances(appearances or [])
        by_id={p['id']:p for p in players}
        api={r['external_id']:r['player_id'] for r in identities if r['source']=='api_football'}
        sources=defaultdict(dict)
        for row in identities:sources[row['player_id']][row['source']]=row['external_id']
        clusters=[];unresolved=[];orphans=[];claims=defaultdict(set)
        for external,record in profiles.items():
            source_id=api.get(str(external));source=by_id.get(source_id)
            profile=record['payload']
            if source is None:
                orphans.append({'external_id':external,'profile':profile});continue
            candidates=[]; match_proof={}
            for p in players:
                if p['id']==source_id or p['external_source']=='api_football':continue
                same_club=p['team_id'] is not None and p['team_id']==source['team_id']
                strength=match_strength(profile,p['name'],same_club)
                if not strength and same_club and p['external_source']=='diretta' and not (profile.get('firstname') and profile.get('lastname')) and initial_and_full_name(profile.get('name'),p['name']):
                    broad={'goalkeeper','defender','midfielder','forward'}
                    compatible=not (p.get('position') in broad and source.get('position') in broad and p['position']!=source['position'])
                    proof=matching_appearances(appearance_index,source_id,p['id']) if compatible else []
                    if proof:
                        strength=1;match_proof[p['id']]=proof
                if strength and sources[p['id']].get('api_football',str(external))==str(external):
                    candidates.append((strength,p))
            if match_proof:
                proven=[p for _,p in candidates if p['id'] in match_proof]
                for p in players:
                    if p['id']==source_id or p['external_source']=='api_football' or any(p['id']==r['id'] for _,r in candidates):continue
                    if any(p['team_id']==q['team_id'] and Counter(name_tokens(p['name']))==Counter(name_tokens(q['name'])) for q in proven) and sources[p['id']].get('api_football',str(external))==str(external):
                        candidates.append((1,p))
            group=[source]+[p for _,p in candidates]
            if not candidates:
                continue
            preferred=[p for _,p in candidates if p['external_source']=='diretta']
            if source['external_source']=='diretta':preferred.append(source)
            if len(preferred)>1:
                unresolved.append({'api_id':external,'reason':'multiple_diretta_identities','candidate_ids':[p['id'] for p in preferred]});continue
            target=preferred[0] if preferred else min(group,key=lambda p:(p['external_source']=='api_football',p['id']))
            conflicts=[]
            combined={}
            for p in group:
                for kind,value in sources[p['id']].items():
                    if kind in combined and combined[kind]!=value:conflicts.append(kind)
                    combined[kind]=value
            if conflicts:
                unresolved.append({'api_id':external,'reason':'conflicting_source_ids','sources':conflicts});continue
            claims[target['id']].add(str(external))
            clusters.append({'canonical_id':target['id'],'canonical_name':target['name'],'api_id':str(external),
                'source_ids':sorted({p['id'] for p in group if p['id']!=target['id']}),
                'reason':'initial_name_and_verified_match_appearances' if match_proof else 'api_profile_full_name_and_unique_context',
                'appearance_evidence':match_proof,'strength':max(s for s,_ in candidates)})
        bad={target for target,values in claims.items() if len(values)>1}
        for row in clusters:
            if row['canonical_id'] in bad:unresolved.append({'api_id':row['api_id'],'reason':'different_api_ids_claim_same_person'})
        clusters=[r for r in clusters if r['canonical_id'] not in bad]
        # A source cannot be moved to two canonical IDs, even under different spellings.
        source_claims=defaultdict(set)
        for row in clusters:
            for source in row['source_ids']:source_claims[source].add(row['canonical_id'])
        bad_sources={source for source,targets in source_claims.items() if len(targets)>1}
        clusters=[r for r in clusters if not bad_sources.intersection(r['source_ids'])]
        return {'clusters':clusters,'unresolved':unresolved,'unlinked_profiles':orphans,
                'cluster_count':len(clusters),'duplicate_count':sum(len(r['source_ids']) for r in clusters)}
