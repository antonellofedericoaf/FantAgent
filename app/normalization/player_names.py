"""Display original spelling; transliterate only for name comparisons."""
import re
import unicodedata
from collections import Counter
from html import unescape

NORDIC_LETTERS = set("ÅåØøÆæÖöÞþÐðÄä")
BALTIC_LETTERS = set("ĀāČčĒēĢģĪīĶķĻļŅņŠšŪūŽžĄąĘęĖėĮįŲųÕõÄäÖöÜü")
BALKAN_LETTERS = set("ĆćĐđČčŽžŠš")


def clean_name(value):
    value = unescape(str(value or ""))
    for _ in range(2):
        if not (any("\x80" <= c <= "\x9f" for c in value) or re.search(r"[ÃÂÄÅ][\x80-\xbf]",value)):
            break
        try:
            repaired = value.encode("latin1").decode("utf-8")
        except (UnicodeError,ValueError):
            break
        if repaired==value:
            break
        value = repaired
    return value

TRANSLITERATION = str.maketrans({
    "ø":"o","Ø":"O","æ":"ae","Æ":"Ae","þ":"th","Þ":"Th","ð":"d","Ð":"D",
    "ł":"l","Ł":"L","œ":"oe","Œ":"Oe","ı":"i","ß":"ss","đ":"dj","Đ":"Dj",
})


def name_tokens(value):
    value = unicodedata.normalize("NFKD", clean_name(value).translate(TRANSLITERATION)).casefold()
    return re.findall(r"[a-z0-9]+", "".join(c for c in value if not unicodedata.combining(c)))


def is_abbreviated(value):
    return bool(re.search(r"(?<!\w)[^\W\d_]\.(?!\w)", clean_name(value), re.UNICODE))


def restore_verified_spelling(current, full):
    if not full or not Counter(name_tokens(current))<=Counter(name_tokens(full)):
        return current
    variants = {}
    for word in re.findall(r"[^\W\d_]+",full):
        key = tuple(name_tokens(word))
        variants.setdefault(key,set()).add(word)
    def replace(match):
        word = match.group()
        # Restore omitted marks; do not silently replace an existing distinct letter.
        if not word.isascii():
            return word
        choices = variants.get(tuple(name_tokens(word)),set())
        if len(choices)==1:
            official = next(iter(choices))
            if any(c in NORDIC_LETTERS | BALTIC_LETTERS | BALKAN_LETTERS for c in official):
                return official
        return word
    return re.sub(r"[^\W\d_]+",replace,current)


def compatible_full_name(short, full):
    if not full or is_abbreviated(full):
        return False
    brief, complete = (name_tokens(v.replace("\'","").replace("’","")) for v in (short,full))
    initials = Counter(t for t in brief if len(t)==1)
    family = Counter(t for t in brief if len(t)>1)
    remaining = Counter(complete)-family
    return bool(initials and family and family<=Counter(complete)
                and initials<=Counter(t[0] for t in remaining.elements()))
