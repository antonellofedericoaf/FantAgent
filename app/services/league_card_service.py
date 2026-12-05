"""Deterministic PNG cards with the two effective lineups and their VT90 votes."""
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def font(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",size)
    except OSError:
        return ImageFont.load_default(size=size)


def fit(draw, text, width, size=44, minimum=22, bold=False):
    text = str(text)[:120]
    while size > minimum and draw.textlength(text,font=font(size,bold)) > width:
        size -= 1
    while draw.textlength(text,font=font(size,bold)) > width and len(text)>1:
        text = text[:-2] + "…"
    return text, font(size,bold)


class LeagueCardService:
    @staticmethod
    def png(result, site_url="", story=False):
        extra = 570 if story else 0
        canvas = Image.new("RGB",(1080,1350+extra),"#071a32")
        draw = ImageDraw.Draw(canvas)
        white, muted, lime, cyan = "#ecf7ff","#a9c0d2","#b9f34a","#18bdd2"

        def text(x,y,value,size=26,color=white,bold=False,anchor="lt"):
            draw.text((x,y),str(value),font=font(size,bold),fill=color,anchor=anchor)

        def fitted(x,y,value,width,size=28,color=white,bold=False,minimum=18):
            label, face = fit(draw,value,width,size,minimum,bold)
            draw.text((x,y),label,font=face,fill=color,anchor="lt")

        def number(value):
            return "—" if value is None else f"{value:g}".replace(".",",")

        logo = Path(__file__).resolve().parents[1]/"web/static/fantagent-mark.png"
        if logo.exists():
            with Image.open(logo) as source:
                mark = source.convert("RGBA");mark.thumbnail((76,76))
                canvas.paste(mark,(48,38),mark)
        text(142,40,"Tattica 90",40,bold=True)
        text(142,92,"SIMULATORE LEGA · VOTI VT90",21,cyan)
        text(50,145,result["season"].replace("-","/")+" · Serie A, giornata "+str(result["round"]),24,muted)
        if result.get("league_round") and result["league_round"] != result["round"]:
            text(1030,148,"Lega · "+str(result["league_round"]),19,muted,anchor="rt")

        # Score columns follow the same home/away order as the lineups below.
        draw.rounded_rectangle((48,194,1032,474),radius=22,fill="#102e48")
        for side,center in [("home",444),("away",826)]:
            team = result[side]
            label, face = fit(draw,team["name"],342,31,20,True)
            draw.text((center,218),label,font=face,fill=white,anchor="mt")
            text(center,262,team["formation"],20,muted,anchor="mt")
            text(center,304,number(team["original_goals"]),43,bold=True,anchor="mt")
            text(center,352,number(team["original_total"])+" punti",20,muted,anchor="mt")
            text(center,390,number(team["simulated_goals"]),45,lime,True,anchor="mt")
            text(center,441,number(team["simulated_total"])+" punti",20,white,anchor="mt")
        text(76,316,"Originale",24,muted,bold=True)
        text(76,403,"Con VT90",24,cyan,bold=True)

        draw.rounded_rectangle((48,490,1032,542),radius=12,fill=lime if result["outcome_changed"] else cyan)
        label, face = fit(draw,result["badge"],920,28,20,True)
        draw.text((540,505),label,font=face,fill="#071a32",anchor="mt")

        # Only the players actually used by the calculation, including substitutions.
        row_step = 31 + extra / 11
        for side,x in [("home",48),("away",552)]:
            team = result[side]
            draw.rounded_rectangle((x,566,x+480,1092+extra),radius=18,fill="#10263e")
            fitted(x+18,587,team["name"],444,28,bold=True)
            count = str(team.get("real_player_count",len(team["players"])))+" calciatori"
            if team.get("office_reserve_count"):
                count += " + "+str(team["office_reserve_count"])+" R.U."
            text(x+18,625,team["formation"]+" · "+count,18,muted)
            text(x+18,661,"R",16,muted,bold=True)
            text(x+55,661,"CALCIATORE",16,muted,bold=True)
            text(x+345,659,"VT90",18,cyan,bold=True,anchor="mt")
            text(x+427,659,"FV",18,muted,bold=True,anchor="mt")
            draw.line((x+18,687,x+462,687),fill="#29435b",width=1)
            for index,player in enumerate(team["players"]):
                y = 699 + index*row_step
                fitted(x+18,y+3,player.get("mantra_position") or player.get("mantra_roles") or player.get("role") or "—",
                       34,18,muted,minimum=9)
                fitted(x+55,y,player["name"],244,29 if story else 24,minimum=18)
                text(x+345,y,("R.U." if player.get("office_reserve") else number(player.get("vt90"))),29 if story else 25,lime,True,anchor="mt")
                text(x+427,y+2,number(player.get("simulated_fantasy")),25 if story else 22,white,anchor="mt")
                if index < len(team["players"])-1:
                    draw.line((x+18,y+row_step-6,x+462,y+row_step-6),fill="#1b344c",width=1)
            draw.line((x+18,1042+extra,x+462,1042+extra),fill="#36516b",width=1)
            text(x+18,1056+extra,"Totale VT90",21,muted,bold=True)
            text(x+456,1053+extra,number(team["simulated_total"]),29,lime,True,anchor="rt")

        text(50,1110+extra,"I VOTI CHE HANNO INCISO DI PIÙ",17,muted,bold=True)
        for index,row in enumerate(result.get("movers",[])[:3]):
            y = 1140+26*index+extra
            fitted(50,y,row["name"],470,20,minimum=17)
            text(580,y,number(row["original_vote"])+" → "+number(row["vt90"])+"  ("+
                 f'{row["delta"]:+g}'.replace(".",",")+")",20,lime)

        kind = "VT90"
        bonus_label = "bonus standard VT90 (stima)" if result.get("inferred_bonus_count") else "bonus della lega"
        fitted(50,1234+extra,kind+" · "+bonus_label+" · FV = VT90 + bonus/malus",980,20,muted,minimum=17)
        text(50,1268+extra,"Simulazione indipendente · "+str(result.get("model_version") or "")[:65],16,muted)
        fitted(50,1300+extra,site_url or "Tattica 90 · Simula la tua partita",980,20,cyan,minimum=16)
        stream = BytesIO();canvas.save(stream,format="PNG",optimize=True)
        return stream.getvalue()
