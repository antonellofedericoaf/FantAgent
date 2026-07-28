from app.core.browser import BrowserManager


browser = BrowserManager(
    headless=False
)

browser.start()

browser.goto("https://www.google.com")

print(browser.title())

browser.screenshot("google.png")

browser.close()