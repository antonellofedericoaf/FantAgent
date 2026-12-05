"""Conservative identity evidence when a provider omits a full player name."""
from app.normalization.player_names import TRANSLITERATION
from collections import Counter,defaultdict
import re
import unicodedata


def tokens(value):
    value=''.join(c for c in unicodedata.normalize('NFKD',(value or '').translate(TRANSLITERATION)).casefold() if not unicodedata.combining(c))
    return re.findall(r'[a-z0-9]+',value)


def initial_and_full_name(short,full):
    brief=tokens(short);complete=tokens(full)
    initials=[t for t in brief if len(t)==1];family=[t for t in brief if len(t)>1]
    if len(initials)!=1 or not family or any(len(t)<4 for t in family) or any(len(t)<2 for t in complete):return False
    if not Counter(family)<=Counter(complete):return False
    given=list((Counter(complete)-Counter(family)).elements())
    return len(given)==1 and given[0].startswith(initials[0])


def index_appearances(rows):
    indexed=defaultdict(lambda:defaultdict(set))
    for row in rows:
        if row.get('minutes') is None or row.get('starter') is None or row.get('source') not in {'diretta','api_football'}:continue
        indexed[row['player_id']][row['match_id']].add((row['minutes'],bool(row['starter']),row['source']))
    return indexed


def matching_appearances(indexed,api_id,local_id):
    first=indexed.get(api_id,{});second=indexed.get(local_id,{})
    matches=[]
    for game in first.keys() & second.keys():
        api={(minutes,starter) for minutes,starter,source in first[game] if source=='api_football'}
        local={(minutes,starter) for minutes,starter,source in second[game] if source=='diretta'}
        if not api or not local:continue
        if len(api)!=1 or len(local)!=1 or api!=local:return []
        minutes,starter=next(iter(api))
        if minutes>=10:matches.append({'match_id':game,'minutes':minutes,'starter':starter})
    # A few coincidental full 90-minute appearances are not enough evidence.
    informative={r['minutes'] for r in matches if r['minutes']<85}
    return sorted(matches,key=lambda r:r['match_id']) if len(matches)>=3 and len(informative)>=2 else []
