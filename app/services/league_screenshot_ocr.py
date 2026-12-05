"""Local OCR for the paired Leghe mobile layout; every extraction is a review draft."""
import csv
import io
import os
import re
import shutil
import subprocess
import threading
import time
import warnings
from contextlib import contextmanager

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

from app.services.league_file_parser import MAX_UPLOAD, normalize, number

SLOTS = threading.BoundedSemaphore(2)
MAX_PIXELS = 12_000_000


@contextmanager
def ocr_slot():
    if not shutil.which(os.getenv("TESSERACT_BIN", "tesseract")):
        raise HTTPException(503, "OCR locale non configurato: installa Tesseract con le lingue italiana e inglese.")
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Sono già in lettura altri screenshot. Riprova tra poco.")
    try:
        yield
    finally:
        SLOTS.release()


def read_image(content):
    if not content or len(content) > MAX_UPLOAD:
        raise ValueError("Carica uno screenshot PNG o JPEG fino a 4 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as raw:
                if raw.format not in {"JPEG", "PNG"} or getattr(raw, "n_frames", 1) != 1:
                    raise ValueError("Usa un singolo screenshot PNG o JPEG.")
                if raw.width * raw.height > MAX_PIXELS or min(raw.size) < 250 or max(raw.size) > 12000:
                    raise ValueError("Immagine troppo grande o troppo piccola: usa lo screenshot originale, fino a 12 megapixel.")
                result = ImageOps.exif_transpose(raw).convert("RGB")
                result.load()
                if result.width >= result.height:
                    raise ValueError("Usa uno screenshot verticale della partita, con entrambe le colonne.")
                return result
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("Immagine non valida o dimensioni eccessive.") from None


def _recognize(image, *, numeric=False, timeout=18, psm=None):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    command = [shutil.which(os.getenv("TESSERACT_BIN", "tesseract")), "stdin", "stdout",
               "-l", "eng" if numeric else "ita+eng", "--psm", str(psm or (7 if numeric else 6)), "--dpi", "300"]
    if numeric:
        command += ["-c", "tessedit_char_whitelist=0123456789.,-SVsv"]
    command.append("tsv")
    environment = {"PATH": os.defpath, "LC_ALL": "C.UTF-8", "OMP_THREAD_LIMIT": "1"}
    if os.getenv("TESSDATA_PREFIX"):
        environment["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
    try:
        process = subprocess.run(command, input=stream.getvalue(), capture_output=True,
                                 timeout=timeout, env=environment, check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(422, "Lettura dello screenshot troppo lunga. Ritaglia l'immagine alla sola partita e riprova.") from None
    except OSError:
        raise HTTPException(503, "OCR locale temporaneamente non disponibile.") from None
    if process.returncode:
        raise HTTPException(503, "OCR locale non disponibile. Verifica Tesseract e le lingue ita/eng.")
    if len(process.stdout) > 2_000_000:
        raise ValueError("Screenshot troppo complesso da leggere.")
    tokens = []
    for row in csv.DictReader(io.StringIO(process.stdout.decode("utf-8", errors="replace")), delimiter="\t"):
        value = row.get("text", "").strip()
        if not value:
            continue
        try:
            tokens.append({"text": value, "x": int(row["left"]), "y": int(row["top"]),
                           "w": int(row["width"]), "h": int(row["height"]), "confidence": float(row["conf"])})
        except (ValueError, KeyError):
            continue
    return tokens


def _markers(image):
    array = np.asarray(image).astype(np.int16)
    r, g, b = array[:, :, 0], array[:, :, 1], array[:, :, 2]
    bright = np.maximum.reduce([r, g, b]) > 110
    masks = {
        "P": bright & (r > b + 22) & (g > b + 15) & (r >= g) & (g > r * .4),
        "D": bright & (g > r + 15) & (g > b + 15),
        "C": bright & (b > r + 15) & (b > g + 15),
        "A": bright & (r > g + 15) & (r > b + 15) & (b >= g * .9),
    }
    height, width = array.shape[:2]
    result = {}
    for side, lower, upper in [("home", .025, .14), ("away", .86, .975)]:
        left, right = int(width * lower), int(width * upper)
        colored = np.logical_or.reduce(list(masks.values()))
        histogram = colored[int(height * .08):int(height * .97), left:right].sum(axis=0)
        center = int(histogram.argmax()) + left
        radius = max(7, int(width * .026))
        counts = {role: mask[:, max(0, center-radius):min(width, center+radius)].sum(axis=1)
                  for role, mask in masks.items()}
        active = np.maximum.reduce(list(counts.values())) >= max(3, width * .006)
        padded = np.r_[False, active, False]
        starts = np.where(np.diff(padded.astype(int)) == 1)[0]
        ends = np.where(np.diff(padded.astype(int)) == -1)[0]
        markers = []
        for start, end in zip(starts, ends):
            if not width * .018 <= end-start <= width * .07:
                continue
            totals = {role: int(count[start:end].sum()) for role, count in counts.items()}
            role = max(totals, key=totals.get)
            markers.append({"y": (start+end)/2, "role": role, "x": center, "height": end-start})
        result[side] = markers
    return result


def _vote(value):
    text = str(value).strip()
    if text in {"-", "–", "—"} or normalize(text) in {"sv", "s v"}:
        return None, "sv"
    if not re.fullmatch(r"-?\d{1,2}(?:[.,]\d{1,2})?", text):
        return None, "unknown"
    value = number(text)
    return (value, "played") if value is not None and -20 <= value <= 40 else (None, "unknown")


def _badge_lines(tokens):
    lines = []
    for token in sorted(tokens,key=lambda t:t["y"]+t["h"]/2):
        center = token["y"]+token["h"]/2
        if lines and abs(center-lines[-1]["center"]) <= max(3,token["h"]*.65):
            lines[-1]["tokens"].append(token)
        else:
            lines.append({"center":center,"tokens":[token]})
    for line in lines:
        line["text"] = "".join(t["text"] for t in sorted(line["tokens"],key=lambda t:t["x"]))
        line["value"],line["state"] = _vote(line["text"])
    return lines


def _numeric_columns(image, markers, header_bottom, row_gap, deadline):
    width,height = image.size
    valid = [m["y"] for rows in markers.values() for m in rows if m["y"]>header_bottom+width*.02]
    top=max(0,int(min(valid,default=0)-row_gap*.35))
    bottom=min(height,int(max(valid,default=height)+row_gap*.7))
    factor=min(6,6000/max(1,bottom-top))
    result={}
    for side,left,right in [("home",.40,.495),("away",.505,.60)]:
        remaining=deadline-time.monotonic()
        if remaining<=.5:
            result[side]=[]
            continue
        x1,x2=int(left*width),int(right*width)
        crop=image.crop((x1,top,x2,bottom))
        crop=ImageOps.autocontrast(ImageOps.grayscale(crop.resize((max(1,round(crop.width*factor)),max(1,round(crop.height*factor))),Image.Resampling.LANCZOS)))
        crop=ImageOps.expand(crop,border=24,fill="white")
        try:
            tokens=_recognize(crop,numeric=True,psm=6,timeout=min(8,remaining))
        except HTTPException as error:
            if error.status_code!=422:
                raise
            tokens=[]
        result[side]=[{**t,"x":x1+(t["x"]-24)/factor,"y":top+(t["y"]-24)/factor,
                       "w":t["w"]/factor,"h":t["h"]/factor} for t in tokens]
    return result



def _name_columns(image, markers, header_bottom, row_gap, deadline):
    """Read each name column separately; the full-page pass remains a fallback."""
    width, height = image.size
    valid = [m["y"] for rows in markers.values() for m in rows if m["y"] > header_bottom+width*.02]
    top = max(0, int(min(valid, default=0)-row_gap*.4))
    bottom = min(height, int(max(valid, default=height)+row_gap*.45))
    factor = min(5, 6500/max(1,bottom-top))
    result = {}
    for side in ["home","away"]:
        remaining = deadline-time.monotonic()
        if remaining <= .5 or not markers[side]:
            result[side] = []
            continue
        center = float(np.median([m["x"] for m in markers[side]]))
        left,right = (center+width*.02,width*.40) if side=="home" else (width*.60,center-width*.02)
        crop = image.crop((int(left),top,int(right),bottom))
        crop = ImageOps.expand(ImageOps.autocontrast(ImageOps.grayscale(crop.resize(
            (max(1,round(crop.width*factor)),max(1,round(crop.height*factor))),Image.Resampling.LANCZOS))),border=24,fill="white")
        try:
            tokens = _recognize(crop,psm=6,timeout=min(5,remaining))
        except HTTPException as error:
            if error.status_code!=422:
                raise
            tokens = []
        result[side] = [{**t,"x":int(left)+(t["x"]-24)/factor,"y":top+(t["y"]-24)/factor,
                         "w":t["w"]/factor,"h":t["h"]/factor} for t in tokens]
    return result


def _dash_in_badge(image, left, right, top, bottom):
    """Recognize actual horizontal ink, never infer a dash from an empty badge."""
    width,height = image.size
    x1,x2 = max(0,int(left)),min(width,int(right))
    y1,y2 = max(0,int(top)),min(height,int(bottom))
    if x2<=x1 or y2<=y1:
        return None
    gray = np.asarray(image.crop((x1,y1,x2,y2)).convert("L"))
    minimum,background = float(gray.min()),float(np.percentile(gray,80))
    if minimum>=230 or background-minimum<18:
        return None
    ink = gray < min(232,minimum+max(6,(background-minimum)*.45))
    ys,xs = np.where(ink)
    if not len(xs):
        return None
    ink_width,ink_height = int(xs.max()-xs.min()+1),int(ys.max()-ys.min()+1)
    center = (float(xs.min())+float(xs.max()))/2
    if (ink_height>max(2,round(width*.008)) or ink_width<max(2,width*.004)
            or ink_width>width*.045 or ink_width/ink_height<1.7
            or not (x2-x1)*.2 <= center <= (x2-x1)*.8):
        return None
    return y1+(float(ys.min())+float(ys.max()))/2


def _row_badges(image, left, right, cy, row_gap, deadline):
    remaining = deadline-time.monotonic()
    if remaining<=.5:
        return []
    top,bottom = max(0,int(cy-row_gap*.2)),min(image.height,int(cy+row_gap*.6))
    crop = image.crop((int(left),top,int(right),bottom))
    crop = ImageOps.expand(ImageOps.autocontrast(ImageOps.grayscale(crop.resize(
        (crop.width*8,crop.height*8),Image.Resampling.LANCZOS))),border=24,fill="white")
    try:
        tokens = _recognize(crop,numeric=True,psm=6,timeout=min(2,remaining))
    except HTTPException as error:
        if error.status_code!=422:
            raise
        tokens = []
    tokens = [{**t,"x":int(left)+(t["x"]-24)/8,"y":top+(t["y"]-24)/8,
               "w":t["w"]/8,"h":t["h"]/8} for t in tokens]
    lines = _badge_lines(tokens)
    if (len(lines)<2 or any(line["state"]=="unknown" for line in lines)) and deadline-time.monotonic()>.5:
        # Truncated names may spill punctuation into the outside edge of a vote crop.
        # Read a second crop without that edge; never strip commas from a number.
        inset = (right-left)*.2
        inner_left,inner_right = (left+inset,right) if right<=image.width/2 else (left,right-inset)
        inner = image.crop((int(inner_left),top,int(inner_right),bottom))
        inner = ImageOps.expand(ImageOps.autocontrast(ImageOps.grayscale(inner.resize(
            (inner.width*8,inner.height*8),Image.Resampling.LANCZOS))),border=24,fill="white")
        try:
            alternative = _recognize(inner,numeric=True,psm=6,timeout=min(2,deadline-time.monotonic()))
        except HTTPException as error:
            if error.status_code!=422:
                raise
            alternative = []
        alternative = [{**t,"x":int(inner_left)+(t["x"]-24)/8,"y":top+(t["y"]-24)/8,
                        "w":t["w"]/8,"h":t["h"]/8} for t in alternative]
        reread = _badge_lines(alternative)
        conflicts = any(a["state"]!="unknown" and b["state"]!="unknown"
                        and abs(a["center"]-b["center"])<row_gap*.14
                        and (a["value"],a["state"])!=(b["value"],b["state"])
                        for a in lines for b in reread)
        if (not conflicts and len(reread)>=len(lines) and 1<=len(reread)<=2
                and all(line["state"]!="unknown" and
                        min(t["confidence"] for t in line["tokens"])>=70 for line in reread)):
            lines = reread
    for lower,upper in [(-.16,.19),(.19,.53)]:
        dash = _dash_in_badge(image,left,right,cy+row_gap*lower,cy+row_gap*upper)
        if dash is not None:
            nearby = [line for line in lines if abs(line["center"]-dash)<row_gap*.16]
            if not nearby or all(line["state"]=="unknown" for line in nearby):
                lines = [line for line in lines if line not in nearby]
                lines.append({"center":dash,"text":"-","value":None,"state":"sv","tokens":[]})
    return sorted(lines,key=lambda line:line["center"])


def parse_screenshot(image):
    width, height = image.size
    deadline=time.monotonic()+26
    scale = min(3, 1800/width, 6000/height)
    processed = ImageEnhance.Contrast(ImageOps.grayscale(
        image.resize((round(width*scale), round(height*scale)), Image.Resampling.LANCZOS))).enhance(1.6)
    tokens = _recognize(processed)
    words = [{**t, "x": t["x"]/scale, "y": t["y"]/scale,
              "w": t["w"]/scale, "h": t["h"]/scale} for t in tokens]
    markers = _markers(image)
    header_scores = [t for t in words if .4*width <= t["x"]+t["w"]/2 <= .6*width
                     and t["y"] < height*.2 and re.fullmatch(r"\d{1,2}[-:]\d{1,2}",t["text"])]
    header_bottom = min((t["y"]+t["h"] for t in header_scores),default=0)
    bench_words = [t for t in words if normalize(t["text"]) == "panchina"]
    bench_y = min((t["y"] for t in bench_words), default=None)
    warnings_list = ["La lettura automatica evidenzia i dati dubbi; puoi correggere nomi, ruoli, voti e panchina.",
                     "Colori e frecce non vengono usati per decidere chi ha giocato."]
    if bench_y is None:
        warnings_list.append("Sezione Panchina non riconosciuta: aggiungi o verifica le riserve.")
    fixture = {"index": 0, "original_score": None}
    first_player_y = height
    gaps = [b["y"]-a["y"] for markers_side in markers.values()
            for a,b in zip(markers_side,markers_side[1:]) if width*.04 < b["y"]-a["y"] < width*.3]
    row_gap = float(np.median(gaps)) if gaps else width*.12
    numeric_words=_numeric_columns(image,markers,header_bottom,row_gap,deadline)
    name_words=_name_columns(image,markers,header_bottom,row_gap,deadline)
    for side in ["home", "away"]:
        players = []
        for marker in markers[side]:
            cy = marker["y"]
            if header_bottom and cy <= header_bottom+width*.02:
                continue
            # Names occupy the outside portion of each half; role icons are excluded.
            minimum, maximum = ((marker["x"] + width*.035, width*.40) if side == "home"
                                else (width*.60, marker["x"]-width*.035))
            tolerance = max(marker["height"]*.85, width*.025)
            names = [t for t in words if minimum <= t["x"]+t["w"]/2 <= maximum
                     and abs(t["y"]+t["h"]/2-cy) <= tolerance
                     and re.search(r"[^\W\d_]", t["text"], re.UNICODE)]
            column_names = [t for t in name_words[side] if minimum <= t["x"]+t["w"]/2 <= maximum
                            and abs(t["y"]+t["h"]/2-cy) <= tolerance
                            and re.search(r"[^\W\d_]",t["text"],re.UNICODE)]
            if column_names and min(t["confidence"] for t in column_names)>=85 and (
                    not names or min(t["confidence"] for t in column_names)>min(t["confidence"] for t in names)):
                names = column_names
            name = " ".join(t["text"] for t in sorted(names, key=lambda t:t["x"]))
            name = re.sub(r"[^\w.'’ -]+$","",name).strip()
            if not name or normalize(name) in {"panchina", "modulo"}:
                continue
            low_x, high_x = (.40*width, .495*width) if side == "home" else (.505*width, .60*width)
            nearby = [t for t in numeric_words[side] if low_x <= t["x"]+t["w"]/2 <= high_x
                      and cy-row_gap*.3 <= t["y"]+t["h"]/2 <= cy+row_gap*.65]
            full_nearby = [t for t in words if t["x"] >= low_x-width*.006
                           and t["x"]+t["w"] <= high_x+width*.006
                           and cy-row_gap*.3 <= t["y"]+t["h"]/2 <= cy+row_gap*.65]
            lines = _badge_lines(nearby)
            full_lines = _badge_lines(full_nearby)
            usable = lambda rows: 1<=len(rows)<=2 and all(r["state"]!="unknown" for r in rows)
            disagreement = (usable(lines) and usable(full_lines) and len(lines)==len(full_lines)
                            and any(abs(a["center"]-b["center"])<row_gap*.14
                                    and (a["value"]!=b["value"] or a["state"]!=b["state"])
                                    for a,b in zip(lines,full_lines)))
            if not usable(lines) and full_lines:
                nearby,lines = full_nearby,full_lines
            if disagreement:
                lines = [{**line,"value":None,"state":"unknown"} for line in lines]
            recovered_badge = False
            if not disagreement and (not usable(lines) or len(lines)<2) and deadline-time.monotonic()>.5:
                retry = _row_badges(image,low_x,high_x,cy,row_gap,deadline)
                if usable(retry) and (len(retry)>len(lines) or not usable(lines)):
                    lines = retry
                    recovered_badge = True
            value,state = (lines[-1]["value"],lines[-1]["state"]) if lines else (None,"unknown")
            base = lines[0]["value"] if len(lines)==2 and lines[0]["state"]=="played" and state=="played" else None
            if base is not None and not 0<=base<=10:
                base = None
            if len(lines)>2:
                base,value,state = None,None,"unknown"
            notes = []
            if disagreement:
                notes.append("Le due letture del voto differiscono: conferma il valore.")
            if recovered_badge:
                notes.append("Voto riletto: verifica il decimale." if state=="played" else "Verifica S.V. riletto.")
            if state == "unknown":
                notes.append("Fantavoto non letto: scegli voto oppure S.V.")
            if "..." in name or "…" in name:
                notes.append("Nome troncato.")
            if min((t["confidence"] for t in names), default=0) < 75:
                notes.append("Nome da rileggere.")
            players.append({"key": f"0-{side}-{len(players)}", "name": name[:120], "role": marker["role"],
                            "club_code": "", "bench": bool(bench_y is not None and cy > bench_y),
                            "vote": base, "fantasy_vote": value, "appearance": state,
                            "_badge_lines":len(lines),"_badge_offset":(lines[0]["center"]-cy)/row_gap if lines else None,
                            "ocr_notes": notes, "ocr_confidence": round(min(t["confidence"] for t in names), 1)})
            first_player_y = min(first_player_y, cy)
        starters = [p for p in players if not p["bench"]]
        if len(players) > 40:
            raise ValueError("Troppi calciatori nello screenshot. Ritaglia alla sola partita.")
        counts = [sum(p["role"] == role for p in starters) for role in ["D", "C", "A"]]
        formation = "-".join(map(str, counts)) if len(starters) == 11 and sum(counts) == 10 else ""
        fixture[side] = {"name": "", "formation": formation, "total": None, "players": players}
    if min(len(fixture[s]["players"]) for s in ["home", "away"]) < 5:
        raise ValueError("Non riesco a leggere entrambe le squadre. Usa uno screenshot verticale completo, con ruoli colorati e panchina.")
    all_players = [p for side in ["home","away"] for p in fixture[side]["players"]]
    dual_mode = sum(p["_badge_lines"]==2 for p in all_players) >= max(3,len(all_players)*.35)
    if not dual_mode:
        for player in all_players:
            player["vote"]=None
    if dual_mode:
        for player in all_players:
            if player["_badge_lines"]==1 and player["_badge_offset"] is not None and player["_badge_offset"]<.15:
                if player["appearance"]=="played" and player["fantasy_vote"]<=10:
                    player["vote"] = player["fantasy_vote"]
                player["fantasy_vote"] = None
                player["appearance"] = "unknown"
                player["ocr_notes"].append("Fantavoto non letto nella doppia riga: completalo.")
    for player in all_players:
        player.pop("_badge_lines",None);player.pop("_badge_offset",None)
    header = [t for t in words if t["y"]+t["h"] < first_player_y-width*.035]
    score_words = [t for t in header if .40*width <= t["x"]+t["w"]/2 <= .60*width]
    score_text = " ".join(t["text"] for t in sorted(score_words,key=lambda t:(round(t["y"]/(width*.03)),t["x"])))
    score = re.search(r"(?<![\d.])(\d{1,2})\s*[-–:]\s*(\d{1,2})(?![\d.])",score_text)
    if score and max(int(score[1]),int(score[2])) <= 20:
        fixture["original_score"] = [int(score[1]),int(score[2])]
    totals = [t for t in score_words if re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?",t["text"])]
    for side in ["home","away"]:
        appropriate = [t for t in totals if (t["x"]+t["w"]/2 < width*.5) == (side == "home")]
        if appropriate:
            fixture[side]["total"] = number(max(appropriate,key=lambda t:t["y"])["text"])
        lower, upper = (.10,.40) if side == "home" else (.60,.90)
        names = [t for t in header if lower*width <= t["x"]+t["w"]/2 <= upper*width
                 and re.search(r"[^\W\d_]",t["text"],re.UNICODE) and not re.search(r"\d-\d",t["text"])]
        if names:
            first_line = min(t["y"] for t in names)
            fixture[side]["name"] = " ".join(t["text"] for t in sorted(
                [t for t in names if abs(t["y"]-first_line)<width*.035],key=lambda t:t["x"]))[:120]
        if "..." in fixture[side]["name"] or "…" in fixture[side]["name"]:
            warnings_list.append("Nome squadra troncato: completalo o scegli il nome da mostrare.")
        if not fixture[side]["name"]:
            fixture[side]["name"] = "Squadra di casa" if side == "home" else "Squadra ospite"
            warnings_list.append("Nome squadra non letto: inseriscilo.")
        if len([p for p in fixture[side]["players"] if not p["bench"]]) != 11:
            warnings_list.append("Verifica gli 11 titolari di "+fixture[side]["name"]+".")
    if any(p["appearance"] == "played" and p["vote"] is None for side in ["home","away"] for p in fixture[side]["players"]):
        warnings_list.append("Sono visibili solo fantavoti: il confronto automatico usa i bonus standard VT90 disponibili, modificabili nei dettagli.")
    return {"format":"image_ocr","season_hint":None,"round_hint":None,"fixtures":[fixture],
            "ocr":{"engine":"Tesseract locale","display":"vote_and_fantasy" if dual_mode else "fantasy_only","reviewed":False,"revision":0,"warnings":list(dict.fromkeys(warnings_list))}}
