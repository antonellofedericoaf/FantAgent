"""Reviewed cross-provider identities, scoped to league simulation.

Pairs use stable provider IDs, never local database IDs. Verified against local
official profiles, player roles and club context (1 December 2026).
They do not merge players or alter source statistics elsewhere in the app.
"""
VERIFIED_IDENTITIES = (
    ("5750", "18967"),    # Ostigard / Leo Skiri Østigård, Genoa.
    ("5792", "10097"),    # Ederson D.S. / Éderson José dos Santos, Atalanta.
    ("7347", "126690"),   # Bowie Kieron / Kieran Bowie, Sassuolo.
    ("6052", "288006"),   # Hojlund / Rasmus Winther Højlund, Napoli.
    ("5589", "22147"),    # Kone Manu / Manu Kone, Roma.
    ("7599", "598615"),   # Lulli / Emanuele Lulli, Roma.
    ("7547", "188319"),   # Kevin Carlos: same Cagliari forward, provider profile and DOB verified 2 Dec 2026.
)


# Secondary identities selectable in older imports; still the same reviewed people.
VERIFIED_PROVIDER_ALIASES = (
    ("sofascore", "974087", "22147"),
    ("sofascore", "1955992", "598615"),
    ("diretta", "zLSwIsl9", "188319"),  # Kevin / Kevin Carlos, born 10 April 2001.
    ("diretta", "hGEv3TTu", "421859"),  # Foe Ondoa: ten matching informative appearances.
)
from app.services.player_name_service import VERIFIED_DISPLAY_NAMES


def verified_links(identities,canonical=None):
    canonical = canonical or (lambda pid: pid)
    by_provider = {}
    for row in identities:
        key = (row["source"],str(row["external_id"]))
        by_provider.setdefault(key,set()).add(canonical(row["player_id"]))
    links = {}
    pairs = [("fantacalcio",listone_id,api_id) for listone_id,api_id in VERIFIED_IDENTITIES]
    for provider, external_id, api_id in [*pairs,*VERIFIED_PROVIDER_ALIASES]:
        source = by_provider.get((provider,external_id),set())
        target = by_provider.get(("api_football",api_id),set())
        # Conflicting provider IDs must be repaired rather than guessed.
        if len(source)==1 and len(target)==1:
            source_id, target_id = next(iter(source)), next(iter(target))
            if source_id != target_id:
                links[source_id] = target_id
    return links
