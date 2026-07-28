from app.core.search import SearchService


search = SearchService()


results = search.search(
    "Napoli Diretta.it"
)


for r in results[:10]:
    print(r)