from app.core.browser import BrowserManager


class FakePlaywright:
    def __init__(self):
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


class FakeBrowser:
    def __init__(self):
        self.close_calls = 0

    def close(self):
        self.close_calls += 1


manager = BrowserManager()
playwright = FakePlaywright()
browser = FakeBrowser()
page = object()

manager.playwright = playwright
manager.browser = browser
manager.page = page

assert manager.start() is page

manager.close()

assert browser.close_calls == 1
assert playwright.stop_calls == 1
assert manager.page is None
assert manager.browser is None
assert manager.playwright is None
