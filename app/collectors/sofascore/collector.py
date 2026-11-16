import re

from app.core.browser import BrowserManager


class SofascoreCollector:

    API_PATTERN = re.compile(
        r"/api/v1/event/(\d+)(?:/(lineups|statistics|incidents))?$"
    )

    def __init__(self, browser=None):
        self.browser = browser or BrowserManager()

    def collect_event(self, event_url):
        page = self.browser.start()
        payloads = {}
        expected = re.search(r'#id:([0-9]+)', event_url)
        expected_event_id = expected.group(1) if expected else None

        def capture(response):
            match = self.API_PATTERN.search(response.url)
            if (
                not match
                or not response.ok
                or (expected_event_id and match.group(1) != expected_event_id)
            ):
                return
            key = match.group(2) or "event"
            try:
                payloads[key] = response.json()
            except Exception:
                return

        page.on("response", capture)
        try:
            self.browser.goto(event_url)
            page.wait_for_timeout(5000)
            if "event" not in payloads:
                raise RuntimeError(
                    "SofaScore non ha restituito i dati partita."
                )
            return {
                "event": payloads["event"].get(
                    "event",
                    payloads["event"],
                ),
                "lineups": payloads.get("lineups"),
                "statistics": payloads.get("statistics"),
                "incidents": payloads.get("incidents"),
                "source_url": event_url,
            }
        finally:
            self.browser.close()

    def discover_team_events(self, team_id, team_url):
        page = self.browser.start()
        payload = {}
        pattern = re.compile(
            rf"/api/v1/team/{team_id}/events/last/\d+$"
        )

        def capture(response):
            if not pattern.search(response.url) or not response.ok:
                return
            try:
                payload.update(response.json())
            except Exception:
                return

        page.on("response", capture)
        try:
            self.browser.goto(team_url)
            page.wait_for_timeout(5000)
            events_by_id = {
                str(event.get('id')): event
                for event in payload.get('events', [])
            }
            # SofaScore paginates from page 0. Starting at page 1 skips
            # the first/latest page and can make a fresh season look empty.
            for page_number in range(0, 11):
                response = page.goto(
                    'https://www.sofascore.com/api/v1/team/'
                    f'{team_id}/events/last/{page_number}',
                    wait_until='domcontentloaded',
                )
                if not response.ok:
                    break
                page_events = response.json().get('events', [])
                if not page_events:
                    break
                events_by_id.update(
                    (str(event.get('id')), event)
                    for event in page_events
                )
            return list(events_by_id.values())
        finally:
            self.browser.close()
