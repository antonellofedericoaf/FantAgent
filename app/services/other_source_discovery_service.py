import re
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup

from app.database.connection import SessionLocal
from app.database.models import Match
from app.normalization.team_names import canonical_team_name
from app.services.other_match_source_service import OtherMatchSourceService


class OtherSourceDiscoveryService:

    BLOCKED_DOMAINS = {
        "diretta.it", "sofascore.com", "facebook.com",
        "instagram.com", "youtube.com", "tiktok.com",
    }
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/138.0 Safari/537.36"
        )
    }

    def discover(self, match_id, limit=6, progress=print):
        db = SessionLocal()
        try:
            match = db.get(Match, match_id)
            if match is None:
                raise ValueError("Partita non trovata.")
            query = self._query(match)
        finally:
            db.close()
        progress(f"Ricerca: {query}")
        results = self._search(query, limit * 3)
        progress(f"Risultati trovati: {len(results)}")
        candidates = []
        for result in results:
            if len(candidates) >= limit:
                break
            url = result["url"]
            domain = urlparse(url).netloc.casefold().removeprefix("www.")
            if any(domain == item or domain.endswith("." + item)
                   for item in self.BLOCKED_DOMAINS):
                progress(f"Scartata fonte gia coperta/non editoriale: {domain}")
                continue
            try:
                document = self._fetch(url)
            except Exception as error:
                progress(f"Pagina non leggibile: {url} ({error})")
                continue
            extracted = self._extract(match, document)
            if extracted["confidence"] < 35:
                progress(
                    f"Scartata per bassa pertinenza "
                    f"({extracted['confidence']}%): {url}"
                )
                continue
            payload = {
                "match_id": match.id,
                "source_name": domain,
                "source_url": url,
                "source_title": document["title"],
                "evidence_text": extracted["evidence"],
                "extracted_data": extracted["data"],
                "confidence": extracted["confidence"],
                "verification_status": "draft",
                "notes": "Bozza generata automaticamente; verificare prima della promozione.",
            }
            saved = OtherMatchSourceService().save(payload)
            candidates.append(saved)
            progress(
                f"Bozza salvata {domain}: affidabilita "
                f"{extracted['confidence']}%"
            )
        comparison = self._compare(candidates)
        OtherMatchSourceService().save_comparison(
            match_id, [row["id"] for row in candidates], comparison
        )
        progress(
            f"Confronto completato: {len(candidates)} fonti utili, "
            f"{len(comparison.get('common_players', []))} nomi condivisi."
        )
        return {
            "match_id": match_id,
            "query": query,
            "sources_saved": len(candidates),
            "comparison": comparison,
        }

    def reextract(self, source_id):
        from app.database.models import OtherMatchSource

        db = SessionLocal()
        try:
            source = db.get(OtherMatchSource, source_id)
            if source is None:
                raise ValueError("Fonte non trovata.")
            match = db.get(Match, source.match_id)
            document = self._fetch(source.source_url)
            extracted = self._extract(match, document)
            source.source_title = document["title"]
            source.evidence_text = extracted["evidence"]
            source.extracted_data = extracted["data"]
            source.confidence = extracted["confidence"]
            db.commit()
            db.refresh(source)
            return {
                "id": source.id,
                "teams": list((source.extracted_data or {}).get("teams", {})),
                "validation": (source.extracted_data or {}).get("match_validation", {}),
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _search(self, query, limit):
        engines = [
            ("https://html.duckduckgo.com/html/", {"q": query}, ".result__a"),
            ("https://www.bing.com/search", {"q": query, "count": str(limit)}, "li.b_algo h2 a"),
        ]
        rows = []
        seen = set()
        for endpoint, params, selector in engines:
            try:
                response = requests.get(
                    endpoint, params=params,
                    headers=self.HEADERS, timeout=30,
                )
                response.raise_for_status()
            except requests.RequestException:
                continue
            soup = BeautifulSoup(response.text, "html.parser")
            for link in soup.select(selector):
                href = link.get("href") or ""
                parsed = urlparse(href)
                if "duckduckgo.com" in parsed.netloc:
                    href = unquote(
                        parse_qs(parsed.query).get("uddg", [""])[0]
                    )
                if href.startswith("http") and href not in seen:
                    rows.append({
                        "url": href,
                        "title": link.get_text(" ", strip=True),
                    })
                    seen.add(href)
                if len(rows) >= limit:
                    return rows
        return rows
    def _fetch(self, url):
        response = requests.get(
            url, headers=self.HEADERS, timeout=25
        )
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if "html" not in content_type:
            raise ValueError("contenuto non HTML")
        soup = BeautifulSoup(response.text, "html.parser")
        for node in soup.select(
            "script,style,noscript,svg,nav,footer,header,form"
        ):
            node.decompose()
        title = soup.title.get_text(" ", strip=True) if soup.title else url
        root = soup.find("article") or soup.find("main") or soup.body
        text = root.get_text("\n", strip=True) if root else ""
        text = re.sub(r"\n{3,}", "\n\n", text)
        return {"url": url, "title": title[:300], "text": text[:40000]}

    def _extract(self, match, document):
        text = document["text"]
        lower = text.casefold()
        home = canonical_team_name(match.home_team)
        away = canonical_team_name(match.away_team)
        score = (
            f"{match.home_score}-{match.away_score}"
            if match.home_score is not None else ""
        )
        confidence = 0
        confidence += 20 if home in canonical_team_name(text[:10000]) else 0
        confidence += 20 if away in canonical_team_name(text[:10000]) else 0
        confidence += 15 if score and score in lower.replace(" ", "") else 0
        keywords = [
            "formazione", "formazioni", "tabellino",
            "sostituzioni", "marcatori", "gol",
        ]
        found_keywords = [word for word in keywords if word in lower]
        confidence += min(30, len(found_keywords) * 7)
        lines = [
            line.strip() for line in text.splitlines()
            if line.strip()
        ]
        lines = self._match_segment(lines, match)
        validation = self._match_validation(match, lines)
        context_indexes = {
            index
            for index, line in enumerate(lines)
            if any(word in line.casefold() for word in (
                home, away, "formaz", "sostit", "marcator",
                " gol", "rete", "ammon", "espuls"
            ))
        }
        relevant = []
        for index in sorted(context_indexes):
            for line in lines[max(0, index - 1):index + 6]:
                if line not in relevant:
                    relevant.append(line)
        teams = self._lineups(lines)
        self._apply_goals(teams, lines)
        evidence = "\n".join(relevant[:120])[:12000]
        player_mentions = [
            player["name"]
            for team_data in teams.values()
            for player in team_data.get("players", [])
        ] or self._player_mentions(relevant)
        data = {
            "extractor": "local-evidence-v2",
            "keywords": found_keywords,
            "player_mentions": player_mentions,
            "teams": teams,
            "events": self._events(relevant),
            "penalty_shootout": self._penalty_shootout(lines),
            "requires_manual_lineup_review": not bool(teams),
            "match_validation": validation,
        }
        return {
            "confidence": min(95, confidence),
            "evidence": evidence or text[:4000],
            "data": data,
        }

    @staticmethod
    def _match_segment(lines, match):
        home = canonical_team_name(match.home_team)
        away = canonical_team_name(match.away_team)
        start = None
        for index, line in enumerate(lines):
            normalized = canonical_team_name(line)
            if (
                "tabellino" in line.casefold()
                and home in normalized
                and away in normalized
            ):
                start = index
                break
        if start is None:
            return lines
        end = len(lines)
        for index in range(start + 1, len(lines)):
            if "tabellino di" in lines[index].casefold():
                end = index
                break
        return lines[start:end]

    @staticmethod
    def _match_validation(match, lines):
        from datetime import datetime

        text = " ".join(lines).casefold()
        compact = re.sub(r"\s+", "", text)
        expected_score = (
            f"{match.home_score}-{match.away_score}"
            if match.home_score is not None and match.away_score is not None
            else None
        )
        score_match = True if expected_score is None else expected_score in compact
        expected_date = datetime.strptime(match.date, "%d.%m.%y").date()
        months = {
            "gennaio": 1, "febbraio": 2, "marzo": 3,
            "aprile": 4, "maggio": 5, "giugno": 6,
            "luglio": 7, "agosto": 8, "settembre": 9,
            "ottobre": 10, "novembre": 11, "dicembre": 12,
        }
        detected_dates = set()
        for day, month, year in re.findall(
            r"\b(\d{1,2})\s+([a-z]+)\s+(20\d{2})\b", text,
        ):
            if month in months:
                detected_dates.add((int(year), months[month], int(day)))
        for day, month, year in re.findall(
            r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b", text,
        ):
            detected_dates.add((int(year), int(month), int(day)))
        expected_tuple = (
            expected_date.year, expected_date.month, expected_date.day,
        )
        date_match = (
            expected_tuple in detected_dates if detected_dates else None
        )
        return {
            "expected_score": expected_score,
            "score_match": score_match,
            "expected_date": expected_date.isoformat(),
            "detected_dates": [
                f"{year:04d}-{month:02d}-{day:02d}"
                for year, month, day in sorted(detected_dates)
            ],
            "date_match": date_match,
            "home_match": canonical_team_name(match.home_team) in canonical_team_name(text),
            "away_match": canonical_team_name(match.away_team) in canonical_team_name(text),
        }

    @classmethod
    def _lineups(cls, lines):
        teams = {}
        heading = re.compile(r"^([A-Z][A-Z ]+)\s*\(([^)]+)\)")
        substitution = re.compile(
            r"^([^()]+?)(?:\s*\((\d+)\s*['\u2032\u2019]?\s*"
            r"(st)?\s+([^)]+)\))?$",
            re.IGNORECASE,
        )
        for index, line in enumerate(lines[:-1]):
            raw = line.strip()
            match = heading.match(raw)
            lineup = raw[match.end():].lstrip(": ").strip() if match else ""
            if (
                not match
                and raw
                and raw == raw.upper()
                and lines[index + 1].lstrip().startswith("(")
            ):
                combined = raw + " " + lines[index + 1].strip()
                match = heading.match(combined)
                lineup = (
                    combined[match.end():].lstrip(": ").strip()
                    if match else ""
                )
            if not match:
                continue
            team_name = " ".join(match.group(1).split()).title()
            if not lineup:
                lineup = lines[index + 1].lstrip(": ").strip()
            if not lineup or "cookie" in lineup.casefold():
                continue
            lineup = re.split(
                r"\bA\s+disp(?:osizione)?\.?\s*:",
                lineup, maxsplit=1, flags=re.IGNORECASE,
            )[0]
            players = []
            for token in re.split(r"[;,]", lineup):
                token = token.strip().strip(".")
                if not token:
                    continue
                parsed = substitution.match(token)
                if not parsed:
                    continue
                starter_name = parsed.group(1).strip(" .:")
                raw_minute = parsed.group(2)
                second_half = parsed.group(3)
                sub_name = (parsed.group(4) or "").strip(" .:")
                out_minute = None
                if raw_minute:
                    out_minute = int(raw_minute)
                    if second_half:
                        out_minute += 45
                players.append({
                    "name": starter_name, "starter": True,
                    "played": True, "minutes": out_minute or 90,
                    "goals": 0, "assists": 0,
                    "out_minute": out_minute,
                })
                if sub_name and out_minute is not None:
                    players.append({
                        "name": sub_name, "starter": False,
                        "played": True,
                        "minutes": max(0, 90 - out_minute),
                        "goals": 0, "assists": 0,
                        "in_minute": out_minute,
                    })
            if len([row for row in players if row["starter"]]) >= 8:
                teams[team_name] = {
                    "formation": match.group(2), "players": players,
                }
        return teams

    @staticmethod
    def _apply_goals(teams, lines):
        pattern = re.compile(
            r"(\d+)\s*['\u2032\u2019]?\s*(st)?\s+"
            r"([A-Za-z][A-Za-z' -]+?)\s*\([A-Z]\)",
            re.IGNORECASE,
        )
        scorers = []
        for line in lines:
            for minute, second_half, name in pattern.findall(line):
                value = int(minute) + (45 if second_half else 0)
                scorers.append((name.strip().casefold(), value))
        for team_data in teams.values():
            for player in team_data.get("players", []):
                player_key = player["name"].casefold()
                for scorer, minute in scorers:
                    if scorer in player_key or player_key in scorer:
                        player["goals"] += 1
                        player.setdefault("goal_minutes", []).append(minute)

    @staticmethod
    def _penalty_shootout(lines):
        outcomes = {
            "gol": "scored", "parato": "saved",
            "palo": "post", "fuori": "missed",
        }
        entries = []
        for line in lines:
            if not any(word in line.casefold() for word in outcomes):
                continue
            for name, team_code, outcome in re.findall(
                r"([^,;]+?)\s*\(([A-Z])\)\s*"
                r"(gol|parato|palo|fuori)",
                line, flags=re.IGNORECASE,
            ):
                clean_name = name.rsplit(":", 1)[-1].strip()
                entries.append({
                    "player": clean_name,
                    "team_code": team_code.upper(),
                    "outcome": outcomes[outcome.casefold()],
                })
        return entries
    @staticmethod
    def _player_mentions(lines):
        names = []
        pattern = re.compile(
            r"\b([A-Z][A-Za-z'-]+(?:\s+[A-Z][A-Za-z'-]+){0,2})\b"
        )
        blocked = {"Serie A", "Coppa Italia", "Primo Tempo", "Secondo Tempo"}
        for line in lines:
            for name in pattern.findall(line):
                if name not in blocked and name not in names:
                    names.append(name)
        return names[:80]

    @staticmethod
    def _events(lines):
        events = []
        minute = re.compile(r"\b(\d{1,3})[']\s*([^.;|]+)")
        for line in lines:
            for value, detail in minute.findall(line):
                events.append({
                    "minute": int(value),
                    "description": detail.strip()[:250],
                })
        return events[:100]

    @staticmethod
    def _compare(candidates):
        support = {}
        for candidate in candidates:
            names = (
                candidate.get("extracted_data", {})
                .get("player_mentions", [])
            )
            for name in names:
                key = " ".join(name.casefold().split())
                support.setdefault(key, {
                    "name": name, "source_ids": []
                })["source_ids"].append(candidate["id"])
        common = [
            row for row in support.values()
            if len(set(row["source_ids"])) >= 2
        ]
        return {
            "source_count": len(candidates),
            "common_players": common,
            "manual_review_required": True,
        }

    @staticmethod
    def _query(match):
        score = (
            f"{match.home_score}-{match.away_score}"
            if match.home_score is not None else ""
        )
        date = (match.date or "").replace(".", " ")
        return (
            f"{match.home_team} {match.away_team} {score} "
            f"{date} tabellino formazione sostituzioni cronaca"
        )
