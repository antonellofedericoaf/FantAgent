"""Active statistics provider and legacy identity used only by archival migration."""
API_FOOTBALL_SOURCE = "api_football"
LEGACY_ADVANCED_SOURCE = "sofascore"
ADVANCED_SOURCES = (API_FOOTBALL_SOURCE,)


def source_priority(source):
    return {API_FOOTBALL_SOURCE: 0, LEGACY_ADVANCED_SOURCE: 1}.get(source, 2)
