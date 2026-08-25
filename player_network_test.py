from app.core.browser import BrowserManager


browser = BrowserManager()

page = browser.start()


def log_request(request):

    url = request.url

    if (
        "api" in url.lower()
        or "player" in url.lower()
        or "data" in url.lower()
        or "graphql" in url.lower()
    ):
        print("\nREQUEST:")
        print(url)


page.on(
    "request",
    log_request
)


page.goto(
    "https://www.diretta.it/giocatore/meret-alex/EBsz2tTd/",
    wait_until="networkidle"
)


input("Premi invio per chiudere...")


browser.close()