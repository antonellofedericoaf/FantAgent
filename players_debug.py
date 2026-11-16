from bs4 import BeautifulSoup
from app.collectors.diretta.collector import DirettaCollector


collector = DirettaCollector()

collector.browser.start()

url = collector.team_resolver.get_team_url(
    "diretta",
    "Napoli"
)

collector.browser.goto(url)

html = collector.browser.html()


soup = BeautifulSoup(
    html,
    "html.parser"
)


player = soup.find(
    string=lambda x: x and "Meret Alex" in x
)


print(player)

if player:
    print("\nPARENT:")
    print(player.parent)

    print("\nGRANDPARENT:")
    print(player.parent.parent)


collector.browser.close()