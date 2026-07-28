from app.core.browser import BrowserManager


class SearchService:

    def __init__(self):
        self.browser = BrowserManager(
            headless=True
        )

    def search(self, query: str):

        self.browser.start()

        page = self.browser.page

        url = (
            "https://duckduckgo.com/?q="
            f"{query.replace(' ', '+')}"
        )

        self.browser.goto(url)

        links = page.locator(
            "a"
        ).evaluate_all(
            """
            elements =>
            elements.map(e => e.href)
            """
        )

        self.browser.close()

        return links