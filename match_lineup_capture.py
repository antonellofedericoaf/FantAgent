import json
import sys

from app.core.browser import BrowserManager


MATCH_URL = sys.argv[1]
browser = BrowserManager(headless=True)
page = browser.start()
responses = []


def capture(response):
    if "/feed/" not in response.url:
        return

    try:
        body = response.body().decode(
            "utf-8",
            errors="replace",
        )
    except Exception:
        body = ""

    responses.append({
        "url": response.url,
        "body": body,
    })


page.on("response", capture)

try:
    page.goto(
        MATCH_URL,
        wait_until="domcontentloaded",
        timeout=60000,
    )
    page.wait_for_timeout(4000)

    lineups = page.get_by_text(
        "FORMAZIONI",
        exact=True,
    ).first

    if lineups.count():
        lineups.click(force=True)
        page.wait_for_timeout(5000)

    print(json.dumps(
        responses,
        ensure_ascii=False,
        indent=2,
    ))
finally:
    browser.close()
