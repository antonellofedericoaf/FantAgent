import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


class ProbableLineupConsensusService:
    CACHE_PATH = Path("data/runtime/probable_lineups_consensus.json")
    SNAPSHOT_DIR = Path("data/probable_lineup_snapshots")
    USER_AGENT = "Mozilla/5.0 (compatible; FantAgent/0.3; local analysis)"
    SOURCES = {
        "gazzetta": {
            "label": "Gazzetta",
            "url": "https://www.gazzetta.it/Calcio/prob_form/?refresh_ce",
            "weight": 1.05,
        },
        "fantacalcio": {
            "label": "Fantacalcio.it",
            "url": "https://www.fantacalcio.it/probabili-formazioni-serie-a",
            "weight": 1.20,
        },
        "sosfanta": {
            "label": "SOS Fanta",
            "url": "https://www.sosfanta.com/lista-formazioni/probabili-formazioni-serie-a/",
            "weight": 1.20,
        },
        "sky": {
            "label": "Sky Sport",
            "url": "https://sport.sky.it/calcio/serie-a/probabili-formazioni",
            "weight": 1.00,
        },
        "sportmediaset": {
            "label": "SportMediaset",
            "url": "https://www.sportmediaset.mediaset.it/probabili-formazioni/serie-a/",
            "weight": 0.95,
        },
        "dazn": {
            "label": "DAZN",
            "url": "https://www.dazn.com/it-IT/news/calcio/probabili-formazioni-serie-a-chi-gioca-indisponibili-e-squalificati/n7xdzcbuno6l1pzsf52p6y1cw",
            "weight": 0.95,
        },
        "corriere": {
            "label": "Corriere dello Sport",
            "url": "https://www.corrieredellosport.it/probabili-formazioni/calcio/serie-a?match=2638134",
            "weight": 0.90,
        },
        "fantamaster": {
            "label": "FantaMaster",
            "url": "https://www.fantamaster.it/probabili-formazioni-serie-a-live/",
            "weight": 1.00,
        },
    }

    def get(self, refresh=False):
        if not refresh and self.CACHE_PATH.exists():
            return json.loads(self.CACHE_PATH.read_text(encoding="utf-8"))
        return self.refresh()

    def refresh(self):
        fetched = {}
        with ThreadPoolExecutor(max_workers=len(self.SOURCES)) as pool:
            futures = {
                pool.submit(self._fetch, key, source): key
                for key, source in self.SOURCES.items()
            }
            for future in as_completed(futures):
                key = futures[future]
                try:
                    fetched[key] = future.result()
                except Exception as error:
                    fetched[key] = {
                        "key": key,
                        **self.SOURCES[key],
                        "status": "error",
                        "error": str(error)[:240],
                        "text": "",
                    }

        detected_days = [
            self._matchday(item.get("text", ""))
            for item in fetched.values()
            if item.get("status") == "ok"
        ]
        detected_days = [day for day in detected_days if day is not None]
        current_matchday = (
            max(set(detected_days), key=detected_days.count)
            if detected_days else None
        )
        for item in fetched.values():
            item["matchday"] = self._matchday(item.get("text", ""))
            if (
                item.get("status") == "ok"
                and current_matchday is not None
                and item["matchday"] is not None
                and item["matchday"] != current_matchday
            ):
                item["status"] = "stale"
                item["error"] = f"Fermi alla giornata {item['matchday']}"

        anchor = fetched.get("sosfanta", {})
        fixtures = self._parse_sosfanta(anchor.get("html", ""))
        available = [
            item for item in fetched.values()
            if item.get("status") == "ok"
        ]
        for fixture in fixtures:
            for team in fixture["teams"]:
                for player in team["starters"]:
                    confirmations = ["sosfanta"]
                    source_probability = player.pop("probability")
                    source_signals = [source_probability]
                    source_details = {
                        "sosfanta": {"status": "published",
                                     "value": source_probability}
                    }
                    for source in available:
                        key = source["key"]
                        if key == "sosfanta":
                            continue
                        signal = self._source_signal(
                            source, player["player"]
                        )
                        source_details[key] = signal
                        if signal["value"] is not None:
                            source_signals.append(float(signal["value"]))
                        if signal["status"] != "absent":
                            confirmations.append(key)
                    player["source_probability"] = source_probability
                    player["probability"] = round(
                        sum(source_signals) / len(source_signals), 1
                    )
                    player["sources_confirming"] = confirmations
                    player["source_details"] = source_details
                    player["confirmations"] = len(confirmations)
                    player["sources_available"] = len(available)
                team["notes"] = self._team_notes(team)

        generated_at = datetime.now(timezone.utc).isoformat()
        result = {
            "model_version": "probable_lineups_consensus_v1.2_editorial_states",
            "generated_at": generated_at,
            "sources": [
                {
                    "key": key,
                    "label": item["label"],
                    "url": item["url"],
                    "weight": item["weight"],
                    "status": item["status"],
                    "error": item.get("error"),
                    "matchday": item.get("matchday"),
                    "fetched_at": item.get("fetched_at"),
                }
                for key, item in fetched.items()
            ],
            "fixtures": fixtures,
            "disclaimer": (
                "Stima editoriale: le percentuali combinano SOS Fanta con "
                "le conferme testuali delle altre testate disponibili."
            ),
        }
        serialized = json.dumps(result, ensure_ascii=False, indent=2)
        self.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.CACHE_PATH.write_text(
            serialized, encoding="utf-8",
        )
        self.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (self.SNAPSHOT_DIR / f"probable-lineups-{stamp}.json").write_text(
            serialized, encoding="utf-8",
        )
        return result

    def _fetch(self, key, source):
        response = requests.get(
            source["url"],
            headers={"User-Agent": self.USER_AGENT},
            timeout=35,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        extra_text = []
        if key == "fantamaster":
            for link in soup.find_all("a", href=True):
                href = link["href"]
                if re.search(r"probabili-formazioni-\d+-giornata-seriea-\d{4}-\d{4}-titolari-ballottaggi", href):
                    article = requests.get(
                        href, headers={"User-Agent": self.USER_AGENT}, timeout=35
                    )
                    article.raise_for_status()
                    extra_text.append(
                        BeautifulSoup(article.text, "html.parser").get_text(
                            " ", strip=True
                        )
                    )
                    break
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    page = browser.new_page()
                    page.goto(source["url"], wait_until="networkidle", timeout=60000)
                    extra_text.append(page.locator("body").inner_text())
                    browser.close()
            except Exception:
                pass
        if key == "sportmediaset":
            match_urls = []
            for link in soup.find_all("a", href=True):
                href = link["href"]
                if "?match=" in href and href not in match_urls:
                    match_urls.append(href)
            for href in match_urls[:20]:
                tab = requests.get(
                    href, headers={"User-Agent": self.USER_AGENT}, timeout=35
                )
                tab.raise_for_status()
                extra_text.append(
                    BeautifulSoup(tab.text, "html.parser").get_text(
                        " ", strip=True
                    )
                )
        raw_text = " ".join([soup.get_text(" ", strip=True), *extra_text])
        text_value = self._normal(" ".join(
            [soup.get_text(" ", strip=True), *extra_text]
        ))
        return {
            "key": key,
            **source,
            "status": "ok",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "html": response.text,
            "text": text_value,
            "raw_text": raw_text,
        }

    def _parse_sosfanta(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        fixtures = []
        for heading in soup.find_all("h3"):
            if self._normal(heading.get_text(" ", strip=True)) != "titolari":
                continue
            previous_teams = []
            for team_heading in heading.find_all_previous("h2"):
                name = " ".join(team_heading.get_text(" ", strip=True).split())
                if name and name.lower() not in {
                    "le squadre di serie a",
                    "probabili formazioni serie a",
                }:
                    previous_teams.append(name)
                if len(previous_teams) == 2:
                    break
            if len(previous_teams) != 2:
                continue
            away, home = previous_teams[0], previous_teams[1]
            previous_formations = []
            for value in heading.find_all_previous(string=True):
                candidate = " ".join(str(value).split())
                if re.match(r"^[1-5](?:-[1-5]){2,4}$", candidate):
                    previous_formations.append(candidate)
                if len(previous_formations) == 2:
                    break
            away_formation = (
                previous_formations[0] if previous_formations else None
            )
            home_formation = (
                previous_formations[1] if len(previous_formations) > 1 else None
            )
            players = []
            node = heading.find_next()
            while node and not (
                getattr(node, "name", None) == "h3"
            ):
                if getattr(node, "name", None) == "li":
                    value = " ".join(node.get_text(" ", strip=True).split())
                    match = re.match(r"^(\d{1,3})%\s+(.+)$", value)
                    if match:
                        players.append({
                            "player": match.group(2).strip(),
                            "probability": min(100, int(match.group(1))),
                        })
                node = node.find_next()
            if len(players) < 22:
                continue
            team_rows = [
                {
                    "team": home, "formation": home_formation,
                    "starters": players[:11], "ballots": [],
                },
                {
                    "team": away, "formation": away_formation,
                    "starters": players[11:22], "ballots": [],
                },
            ]
            ballot_heading = node
            if ballot_heading and self._normal(
                ballot_heading.get_text(" ", strip=True)
            ) == "ballottaggi":
                ballot_node = ballot_heading.find_next()
                while ballot_node and not (
                    getattr(ballot_node, "name", None) == "h3"
                ):
                    if getattr(ballot_node, "name", None) == "li":
                        value = " ".join(
                            ballot_node.get_text(" ", strip=True).split()
                        )
                        match = re.match(
                            r"^(\d{1,3})%\s*-\s*(\d{1,3})%\s+(.+?)\s+-\s+(.+)$",
                            value,
                        )
                        if match:
                            ballot = {
                                "first_probability": int(match.group(1)),
                                "second_probability": int(match.group(2)),
                                "first": match.group(3).strip(),
                                "second": match.group(4).strip(),
                            }
                            target = self._ballot_team(ballot, team_rows)
                            target["ballots"].append(ballot)
                    ballot_node = ballot_node.find_next()
            fixtures.append({
                "fixture": f"{home} - {away}",
                "home_team": home,
                "away_team": away,
                "teams": team_rows,
            })
        return fixtures

    def _ballot_team(self, ballot, teams):
        names = {
            self._normal(player["player"])
            for player in teams[0]["starters"]
        }
        return (
            teams[0]
            if self._normal(ballot["first"]) in names
            else teams[1]
        )

    def _structured_source_signal(self, source, player):
        key = source.get("key")
        html = source.get("html", "")
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")
        wanted = self._normal(player)
        if key == "fantamaster":
            raw = source.get("raw_text", "")
            for variant in {wanted, wanted.split()[-1]} if wanted.split() else {wanted}:
                match = re.search(rf"(?<![A-Za-z]){re.escape(variant)}\s+(\d{{1,3}})%", raw, re.IGNORECASE)
                if match:
                    return {"status": "published", "value": int(match.group(1)), "estimated": False}
        if key == "dazn":
            for cell in soup.select("table td"):
                cell_raw = cell.get_text(" ", strip=True)
                cell_tokens = set(self._normal(cell_raw).split())
                if not (set(wanted.split()) & cell_tokens):
                    continue
                if "(" in cell_raw:
                    before = cell_raw[:cell_raw.find("(")].strip()
                    inside = cell_raw[cell_raw.find("(") + 1:cell_raw.rfind(")")].strip()
                    if set(wanted.split()) & set(self._normal(before).split()):
                        return {"status": "ballot", "value": 60, "opponent": inside, "estimated": True}
                    return {"status": "ballot", "value": 40, "opponent": before, "estimated": True}
                return {"status": "starter", "value": 90, "estimated": True}
        if key == "sportmediaset":
            source_tokens = set(source.get("text", "").split())
            player_tokens = set(wanted.split())
            if player_tokens and player_tokens & source_tokens:
                return {"status": "starter", "value": 90, "estimated": True}
        if key == "fantacalcio":
            for node in soup.select("li.player-item.pill"):
                text = " ".join(node.get_text(" ", strip=True).split())
                match = re.search(r"(.+?)\s+(\d{1,3})%$", text)
                if match and self._normal(match.group(1)) == wanted:
                    return {"status": "published", "value": int(match.group(2)),
                            "estimated": False}
        if key == "gazzetta":
            for container in soup.find_all(["p", "li", "div"]):
                container_text = " ".join(container.get_text(" ", strip=True).split())
                if "Ballottaggio:" not in container_text:
                    continue
                body = container_text.split("Ballottaggio:", 1)[1]
                for item in body.split(","):
                    names_part = item.split("%", 1)[0].strip()
                    perc_match = re.search(r"(\d+(?:-\d+)*)$", names_part)
                    if not perc_match:
                        continue
                    percentages = [int(v) for v in perc_match.group(1).split("-")]
                    names = [name.strip() for name in names_part[:perc_match.start()].strip().split("-") if name.strip()]
                    matches = [i for i, name in enumerate(names) if set(self._normal(name).split()) & set(wanted.split())]
                    if matches:
                        index = matches[0]
                        opponents = [name for i, name in enumerate(names) if i != index]
                        value = percentages[index] if index < len(percentages) else 50
                        return {"status": "ballot", "value": value, "opponent": " / ".join(opponents), "estimated": True}
            node = soup.find(
                "span", class_="lineup-team__name",
                string=lambda value: value and (self._normal(value) == wanted or self._normal(value).split()[0:1] == wanted.split()[0:1]),
            )
            if node:
                return {"status": "starter", "value": 90, "estimated": True}
        if key == "corriere":
            node = soup.find(
                string=lambda value: value and (set(self._normal(value).split()) & set(wanted.split()))
            )
            if node and node.parent.name == "span":
                return {"status": "starter", "value": 90, "estimated": True}
    def _source_signal(self, source, player):
        structured = self._structured_source_signal(source, player)
        if structured is not None:
            return structured
        source_text = source.get("text", "")
        source_key = source.get("key")
        normalized = self._normal(player)
        if not normalized:
            return {"status": "absent", "value": None, "estimated": True}
        variants = {normalized}
        tokens = normalized.split()
        if tokens and len(tokens[0]) >= 5:
            variants.add(tokens[0])
        if len(tokens) > 1 and len(tokens[-1]) >= 5:
            variants.add(tokens[-1])
        positions = []
        for variant in variants:
            positions.extend(
                match.start() for match in re.finditer(
                    rf"(?<![a-z0-9]){re.escape(variant)}(?![a-z0-9])",
                    source_text,
                )
            )
        if not positions:
            return {"status": "absent", "value": None, "estimated": True}
        markers = {
            "starter": ("titolari", "undici titolare"),
            "ballot": ("ballottaggi", "ballottaggio", "in dubbio"),
            "bench": ("panchina", "riserve"),
            "unavailable": ("indisponibili", "squalificati", "infortunati"),
        }
        candidates = []
        for position in positions:
            best_status, best_distance = None, 81
            for status, labels in markers.items():
                for label in labels:
                    marker = source_text.rfind(label, max(0, position - 80), position)
                    if marker >= 0 and position - marker < best_distance:
                        best_status, best_distance = status, position - marker
            if best_status:
                candidates.append((best_distance, best_status))
        if candidates:
            _, status = min(candidates)
            value = {"unavailable": 0, "ballot": 50,
                     "starter": 90, "bench": 15}[status]
            return {"status": status, "value": value, "estimated": True}
        return {"status": "mentioned", "value": 85, "estimated": True}

    def _mentions_player(self, source_text, player):
        normalized = self._normal(player)
        if not normalized:
            return False
        variants = {normalized}
        tokens = normalized.split()
        if tokens and len(tokens[0]) >= 5:
            variants.add(tokens[0])
        if len(tokens) > 1 and len(tokens[-1]) >= 5:
            variants.add(tokens[-1])
        return any(
            re.search(rf"(?<![a-z0-9]){re.escape(value)}(?![a-z0-9])", source_text)
            for value in variants
        )

    @staticmethod
    def _matchday(value):
        match = re.search(
            r"(?:giornata\s+(\d{1,2})|(\d{1,2})\s*(?:a|o)?\s*giornata)",
            value or "",
        )
        if not match:
            return None
        return int(match.group(1) or match.group(2))

    @staticmethod
    def _team_notes(team):
        ballots = team.get("ballots", [])
        if not ballots:
            return "Undici senza ballottaggi espliciti nella fonte percentuale."
        close = sum(
            abs(item["first_probability"] - item["second_probability"]) <= 10
            for item in ballots
        )
        return (
            f"{len(ballots)} ballottaggi segnalati"
            + (f", di cui {close} molto aperti." if close else ".")
        )

    @staticmethod
    def _normal(value):
        plain = unicodedata.normalize("NFKD", (value or "").casefold())
        return " ".join(
            re.sub(
                r"[^a-z0-9]+",
                " ",
                "".join(
                    char for char in plain
                    if not unicodedata.combining(char)
                ),
            ).split()
        )
