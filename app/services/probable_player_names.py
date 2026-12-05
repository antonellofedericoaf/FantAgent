"""Conservative aliases confined to one team's published candidates."""
from app.normalization.player_names import TRANSLITERATION
import re
import unicodedata


def normal(value):
    value = ''.join(c for c in unicodedata.normalize('NFKD',value.translate(TRANSLITERATION).casefold()) if not unicodedata.combining(c))
    return ' '.join(re.findall('[a-z0-9]+',value))


def player_aliases(rows):
    names = {normal(p.get('player','')) for _,_,team in rows
             for p in team.get('starters',[])+team.get('signals',[]) if p.get('player')}
    tokens = {name:name.split() for name in names}
    aliases = {}
    for name,parts in tokens.items():
        full = [p for p in parts if len(p)>1]
        initials = [p for p in parts if len(p)==1]
        candidates = []
        for other,words in tokens.items():
            if name==other or len(words)<len(full) or any(len(w)==1 for w in words):
                continue
            if not set(full).issubset(words):
                continue
            rest = [w for w in words if w not in full]
            if initials and not all(any(w.startswith(i) for w in rest) for i in initials):
                continue
            if set(full)==set(words) or rest:
                candidates.append(other)
        # Keep maximal full names, so "Paz", "Nico Paz" and "Nicolas Paz"
        # remain ambiguous rather than arbitrarily identifying different names.
        maximal = [c for c in candidates if not any(set(tokens[c]) < set(tokens[o]) for o in candidates)]
        if len(maximal)==1:
            aliases[name]=maximal[0]
        elif not maximal and initials:
            base=' '.join(full)
            variants={tuple(p for p in words if len(p)==1) for words in tokens.values()
                      if [p for p in words if len(p)>1]==full and any(len(p)==1 for p in words)}
            if base in names and len(variants)==1:
                aliases[name]=aliases.get(base,base)
    return aliases
