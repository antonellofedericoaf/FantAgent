from app.collectors.diretta.collector import DirettaCollector


collector = DirettaCollector()

collector.browser.start()

url = collector.team_resolver.get_team_url(
    "diretta",
    "Napoli"
)

collector.browser.goto(url)

html = collector.browser.html()


keywords = [
    "Calendario",
    "Risultati",
    "Napoli",
    "Serie A",
    "prossime",
    "Formazione"
]


for key in keywords:

    print(
        key,
        html.lower().find(key.lower())
    )


collector.browser.close()