from playwright.sync_api import sync_playwright


with sync_playwright() as p:

    browser = p.chromium.launch(
        headless=True
    )

    page = browser.new_page()


    def log_request(request):

        print(
            request.method,
            request.url
        )


    page.on(
        "request",
        log_request
    )


    page.goto(
        "https://www.diretta.it/squadra/napoli/",
        wait_until="networkidle"
    )


    browser.close()