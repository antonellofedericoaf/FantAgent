import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from app.core.browser import BrowserManager


DEFAULT_PLAYER_URL = (
    "https://www.diretta.it/giocatore/"
    "meret-alex/EBsz2tTd/"
)
PLAYER_URL = (
    sys.argv[1]
    if len(sys.argv) > 1
    else DEFAULT_PLAYER_URL
)
OUTPUT_ROOT = Path("network_captures")

SEARCH_TERMS = (
    "appearance",
    "assist",
    "card",
    "clean",
    "goal",
    "incident",
    "lineup",
    "match",
    "minute",
    "participant",
    "performance",
    "playing",
    "rating",
    "save",
    "season",
    "statistic",
    "summary",
    "tournament",
    "yellow",
)


def safe_name(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "_", value)
    return value.strip("._")[:90] or "response"


def matching_terms(text: str) -> list[str]:
    lowered = text.lower()
    return [term for term in SEARCH_TERMS if term in lowered]


run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
output_dir = OUTPUT_ROOT / run_id
output_dir.mkdir(parents=True, exist_ok=False)

browser = BrowserManager(headless=True)
page = browser.start()

responses = []
phase = "initial_load"
counter = 0


def capture_response(response):
    global counter

    request = response.request
    content_type = response.headers.get("content-type", "").lower()
    is_network_data = (
        request.resource_type == "document"
        or
        request.resource_type in {"xhr", "fetch"}
        or "json" in content_type
        or "graphql" in response.url.lower()
        or "api" in response.url.lower()
    )

    if not is_network_data:
        return

    counter += 1
    response_number = counter
    parsed_url = urlparse(response.url)
    stem = safe_name(Path(parsed_url.path).name or parsed_url.netloc)

    record = {
        "number": response_number,
        "phase": phase,
        "method": request.method,
        "resource_type": request.resource_type,
        "status": response.status,
        "content_type": content_type,
        "url": response.url,
        "request_post_data": request.post_data,
        "body_file": None,
        "matched_terms": [],
        "error": None,
    }

    try:
        body = response.body()
        text = body.decode("utf-8", errors="replace")
        terms = matching_terms(f"{response.url}\n{text}")
        record["matched_terms"] = terms

        extension = ".json" if "json" in content_type else ".txt"
        filename = f"{response_number:03d}_{phase}_{stem}{extension}"
        (output_dir / filename).write_text(text, encoding="utf-8")
        record["body_file"] = filename

    except Exception as exc:
        record["error"] = str(exc)

    responses.append(record)
    marker = f" terms={','.join(record['matched_terms'])}" if record["matched_terms"] else ""
    print(
        f"[{response_number:03d}] {phase} {request.resource_type} "
        f"{response.status} {response.url}{marker}"
    )


page.on("response", capture_response)

print(f"Output: {output_dir}")
print(f"Loading: {PLAYER_URL}")

try:
    page.goto(PLAYER_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(8000)

    initial_url = page.url
    print(f"Loaded URL: {initial_url}")
    (output_dir / "initial_page.html").write_text(
        page.content(),
        encoding="utf-8",
    )
    (output_dir / "initial_visible_text.txt").write_text(
        page.locator("body").inner_text(),
        encoding="utf-8",
    )

    phase = "summary_click"
    summary = page.get_by_text(
        re.compile(r"^\s*RIEPILOGO\s*$", re.IGNORECASE)
    ).first

    if summary.count():
        if summary.get_attribute("aria-current") == "page":
            print("RIEPILOGO is already selected")
        else:
            summary.click(timeout=10000, force=True)
            print("Clicked RIEPILOGO")
    else:
        print("RIEPILOGO not found or already selected")

    page.wait_for_timeout(8000)
    print(f"Final URL: {page.url}")

    phase = "load_more_matches"
    load_more = page.get_by_text(
        re.compile(
            r"^\s*MOSTRA\s+PI[ÙU]\s+INCONTRI\s*$",
            re.IGNORECASE,
        )
    ).first

    if load_more.count():
        load_more.click(timeout=10000, force=True)
        print("Clicked MOSTRA PIÙ INCONTRI")
        page.wait_for_timeout(8000)
        (output_dir / "expanded_matches_page.html").write_text(
            page.content(),
            encoding="utf-8",
        )
        (output_dir / "expanded_matches_visible_text.txt").write_text(
            page.locator("body").inner_text(),
            encoding="utf-8",
        )
    else:
        print("MOSTRA PIÙ INCONTRI not found")

    phase = "post_click_reload"
    page.reload(wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(8000)
    (output_dir / "reloaded_page.html").write_text(
        page.content(),
        encoding="utf-8",
    )
    (output_dir / "reloaded_visible_text.txt").write_text(
        page.locator("body").inner_text(),
        encoding="utf-8",
    )
    print("Reload completed")

finally:
    metadata = {
        "player_url": PLAYER_URL,
        "final_url": page.url,
        "captured_at": datetime.now().isoformat(),
        "responses_count": len(responses),
        "responses": responses,
    }
    (output_dir / "index.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    interesting = [item for item in responses if item["matched_terms"]]
    (output_dir / "interesting.json").write_text(
        json.dumps(interesting, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    browser.close()

print(f"Captured responses: {len(responses)}")
print(f"Interesting responses: {len(interesting)}")
print(f"Index: {output_dir / 'index.json'}")
