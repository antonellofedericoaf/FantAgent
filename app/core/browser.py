from playwright.sync_api import sync_playwright


class BrowserManager:

    def __init__(self, headless=True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.page = None

    def start(self):

        if self.page is not None:
            return self.page

        self.playwright = sync_playwright().start()

        self.browser = self.playwright.chromium.launch(
            headless=self.headless
        )

        self.page = self.browser.new_page(
            user_agent=(
                "Mozilla/5.0 "
                "(Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/138.0 Safari/537.36"
            )
        )

        self.page.route(
            "**/*",
            lambda route: (
                route.abort()
                if route.request.resource_type
                in {
                    "font",
                    "image",
                    "media",
                    "stylesheet",
                }
                else route.continue_()
            ),
        )

        self.page.set_default_timeout(30000)

        return self.page

    def goto(self, url):

        self.page.goto(
            url,
            wait_until="domcontentloaded"
        )

    def html(self):
        content = self.page.locator("html").inner_html(
            timeout=30000
        )
        return f"<html>{content}</html>"

    def title(self):

        return self.page.title()

    def screenshot(self, filename):

        self.page.screenshot(path=filename)

    def close(self):

        if self.browser:
            self.browser.close()

        if self.playwright:
            self.playwright.stop()

        self.page = None
        self.browser = None
        self.playwright = None
