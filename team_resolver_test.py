from app.core.team_resolver import TeamResolver


resolver = TeamResolver()


url = resolver.get_team_url(
    "diretta",
    "Napoli"
)


print(url)