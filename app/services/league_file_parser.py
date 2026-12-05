"""Bounded Excel/CSV parser for paired Classic or Mantra formation blocks."""
import csv
import math
import re
import zipfile
from io import BytesIO, StringIO
from pathlib import PurePath

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

from app.services.league_substitution_service import STANDARD_FORMATIONS
from app.services.league_mantra_service import FORMATIONS as MANTRA_FORMATIONS, parse_roles, classic_role
from app.normalization.player_names import name_tokens

MAX_UPLOAD = 4 * 1024 * 1024
MAX_MATCHES = 20
ROLES = {"P", "D", "C", "A"}


def normalize(value):
    return " ".join(name_tokens(value))


def number(value):
    if value is None or str(value).strip().upper() in {"", "-", "–", "—", "SV", "S.V.", "S.V", "N.D.", "ND"}:
        return None
    if isinstance(value, bool):
        raise ValueError("Valore numerico non valido.")
    try:
        result = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError("Voto o totale non numerico: " + str(value)[:30]) from None
    if not math.isfinite(result) or not -100 <= result <= 500:
        raise ValueError("Voto o totale fuori intervallo.")
    return result


def _rows(content, filename):
    if not content or len(content) > MAX_UPLOAD:
        raise ValueError("Carica un file Excel o CSV fino a 4 MB.")
    extension = PurePath(filename).suffix.lower()
    if extension == ".xlsx":
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 600 or sum(e.file_size for e in entries) > 20 * 1024 * 1024:
                    raise ValueError("File Excel troppo complesso o espanso.")
                if any("vbaproject" in e.filename.casefold() or "externallinks/" in e.filename.casefold() for e in entries):
                    raise ValueError("Usa un file Excel senza macro o collegamenti esterni.")
            workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
            try:
                if len(workbook.worksheets) != 1:
                    raise ValueError("Esporta una sola giornata in un unico foglio Excel.")
                sheet = workbook.active
                if (sheet.max_row or 0) > 5000 or (sheet.max_column or 0) > 80:
                    raise ValueError("File troppo grande: massimo 5.000 righe e 80 colonne.")
                result = []
                for index, row in enumerate(sheet.iter_rows(values_only=True,max_col=80,max_row=min(sheet.max_row or 5001,5001))):
                    if index >= 5000:
                        raise ValueError("Troppe righe nel file.")
                    if any(isinstance(value, str) and value.startswith("=") for value in row):
                        raise ValueError("Esporta i valori del foglio, senza formule.")
                    result.append(list(row))
                return result
            finally:
                workbook.close()
        except (zipfile.BadZipFile, KeyError, OSError, InvalidFileException, DefusedXmlException, ParseError):
            raise ValueError("File Excel non valido.") from None
    if extension != ".csv":
        raise ValueError("Questa versione accetta .xlsx e .csv Classico.")
    try:
        source = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = content.decode("cp1252")
    header = next((line for line in source.splitlines() if "ruolo" in line.casefold() and "calciatore" in line.casefold()), "")
    delimiter = max([";", "\t", ","], key=header.count)
    if not header or not header.count(delimiter):
        raise ValueError("Non trovo le colonne Ruolo e Calciatore nel CSV.")
    result = []
    try:
        for row in csv.reader(StringIO(source), delimiter=delimiter, strict=True):
            if len(result) >= 5000 or len(row) > 80:
                raise ValueError("File troppo grande: massimo 5.000 righe e 80 colonne.")
            result.append(row)
    except csv.Error:
        raise ValueError("CSV non valido: controlla separatori e virgolette.") from None
    return result


def parse_league_file(content, filename):
    rows = _rows(content, filename)
    cell = lambda row, index: row[index] if 0 <= index < len(row) else None
    headers = []
    for index, row in enumerate(rows):
        offsets = [i for i, v in enumerate(row) if normalize(v) == "ruolo"]
        if len(offsets) == 2 and all(normalize(cell(row, offset+1)) == "calciatore" for offset in offsets):
            headers.append((index, offsets))
    if not 1 <= len(headers) <= MAX_MATCHES:
        raise ValueError("Servono da 1 a 20 partite con due colonne affiancate, formato a colonne Ruolo/Calciatore.")
    fixtures = []
    for match_index, (start, offsets) in enumerate(headers):
        end = headers[match_index+1][0] if match_index+1 < len(headers) else len(rows)
        metadata = rows[max(0, start-6):start]
        score = next((re.fullmatch(r"\s*(\d{1,2})\s*[-:]\s*(\d{1,2})\s*", str(v))
                      for row in reversed(metadata) for v in row if re.fullmatch(r"\s*\d{1,2}\s*[-:]\s*\d{1,2}\s*", str(v))), None)
        fixture = {"index": match_index, "original_score": list(map(int, score.groups())) if score else None}
        for side_index, side in enumerate(["home", "away"]):
            offset = offsets[side_index]
            limit = offsets[1]-1 if side_index == 0 else len(rows[start])
            labels = {normalize(cell(rows[start], j)): j for j in range(offset, limit)}
            required = {"calciatore", "v", "fv"}
            if not required.issubset(labels):
                raise ValueError("Mancano V e FV. Esporta voti e fantavoti, non soltanto il risultato.")
            module_index = next((i for i in range(len(metadata)-1, -1, -1)
                                 if normalize(cell(metadata[i], offset)) == "modulo"), None)
            if module_index is None:
                raise ValueError("Riga Modulo/Totale mancante.")
            module = metadata[module_index]
            name = cell(metadata[module_index-1], offset) if module_index else None
            if not name or len(str(name)) > 120:
                raise ValueError("Nome squadra mancante o troppo lungo.")
            total_col = next((j+1 for j in range(offset, min(limit, len(module)))
                              if normalize(cell(module, j)) == "totale"), None)
            team = {"name": str(name).strip(), "formation": str(cell(module, offset+1) or ""),
                    "total": number(cell(module, total_col)) if total_col is not None else None, "players": []}
            mantra = (team["formation"] in MANTRA_FORMATIONS and team["formation"] not in STANDARD_FORMATIONS
                      or any(parse_roles(cell(row,offset)) and str(cell(row,offset)).strip().upper() not in ROLES
                             for row in rows[start+1:end]))
            team["game_mode"] = "mantra" if mantra else "classic"
            bench = False
            for row in rows[start+1:end]:
                role = str(cell(row, offset) or "").strip().upper()
                if normalize(role) == "panchina":
                    bench = True
                    continue
                mantra_roles = parse_roles(role)
                if mantra and role == "P":
                    mantra_roles = ("POR",)
                if role not in ROLES and not (mantra and mantra_roles):
                    continue
                if mantra:
                    if not mantra_roles:
                        raise ValueError("Ruolo Mantra non riconosciuto: "+role)
                    role = classic_role(mantra_roles)
                name = str(cell(row, labels["calciatore"]) or "").strip()
                if not name or len(name) > 120:
                    raise ValueError("Nome calciatore mancante o troppo lungo.")
                vote, fantasy = number(cell(row, labels["v"])), number(cell(row, labels["fv"]))
                if vote is not None and not 0 <= vote <= 10:
                    raise ValueError("Il voto puro deve essere tra 0 e 10.")
                if fantasy is not None and not -20 <= fantasy <= 40:
                    raise ValueError("Fantavoto fuori intervallo.")
                # Leghe exports a zero fantasy total as "-" in some rows, distinct from "SV".
                # Accept it only when the explicit bonus/malus contributions prove that total.
                if vote is not None and fantasy is None and str(cell(row,labels["fv"]) or "").strip() in {"-","–","—"}:
                    event_columns = [labels[k] for k in ("g","gs","au","rs","rsb","rp","a","as","ag","pi") if k in labels]
                    if event_columns and abs(vote+sum(number(cell(row,j)) or 0 for j in event_columns))<.000001:
                        fantasy = 0.0
                if (vote is None) != (fantasy is None):
                    raise ValueError(name+": voto e fantavoto devono essere entrambi presenti, oppure entrambi S.V.")
                team["players"].append({"key": f"{match_index}-{side}-{len(team['players'])}",
                    "role": role, "name": name, "club_code": str(cell(row, labels.get("sq", -1)) or "")[:12],
                    "vote": vote, "fantasy_vote": fantasy, "bench": bench})
                if mantra:
                    team["players"][-1]["mantra_roles"] = "/".join(mantra_roles)
            starters = [p for p in team["players"] if not p["bench"]]
            if len(starters) != 11 or len(team["players"]) > 40 or sum(p["role"] == "P" for p in starters) != 1:
                raise ValueError("Ogni squadra deve avere 11 titolari, un portiere e una panchina valida.")
            if mantra:
                if team["formation"] not in MANTRA_FORMATIONS:
                    raise ValueError(team["name"]+": modulo Mantra non riconosciuto.")
                if len(team["players"])-11>12:
                    raise ValueError("La panchina Mantra ammette al massimo 12 calciatori.")
                fixture[side] = team
                continue
            if team["formation"] not in STANDARD_FORMATIONS:
                raise ValueError(team["name"] + ": modulo Classico non riconosciuto.")
            counts = [sum(p["role"] == role for p in starters) for role in ["D","C","A"]]
            initial_formation = "-".join(map(str, counts))
            if initial_formation not in STANDARD_FORMATIONS:
                raise ValueError(team["name"] + ": i ruoli degli 11 titolari non formano un modulo Classico valido.")
            if initial_formation != team["formation"]:
                # Exports can label the final module above the original starters.
                # Keep the source value; substitutions start from the listed eleven.
                team["declared_formation"] = team["formation"]
                team["formation"] = initial_formation
            fixture[side] = team
        fixtures.append(fixture)
    modes = {f[side]["game_mode"] for f in fixtures for side in ("home","away")}
    if len(modes)>1:
        raise ValueError("Esporta una giornata con un solo sistema di gioco, Classic oppure Mantra.")
    intro = " ".join(str(v or "") for row in rows[:4] for v in row)[:4000]
    season = re.search(r"(20\d{2})\s*[-/]\s*(20\d{2})", intro)
    round_match = re.search(r"giornata\s*(\d{1,2})", intro, re.I)
    return {"format": "xlsx" if filename.lower().endswith(".xlsx") else "csv", "fixtures": fixtures,
            "game_hint":next(iter(modes)),
            "season_hint": "-".join(season.groups()) if season else None,
            "round_hint": int(round_match[1]) if round_match and 1 <= int(round_match[1]) <= 38 else None}
