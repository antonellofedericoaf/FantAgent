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


print("TITLE:")
print(soup.title.text)


print("\nH1:")
for h in soup.find_all("h1"):
    print(h.text.strip())


print("\nLINK INTERESSANTI:")
for a in soup.find_all("a")[:20]:

    text = a.text.strip()

    if text:
        print(text)


collector.browser.close()