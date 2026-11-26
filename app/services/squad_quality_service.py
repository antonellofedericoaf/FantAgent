"""Plain-language, half-star summary on the existing 0–100 quality scale."""
from math import floor


class SquadQualityService:
    @staticmethod
    def review(result):
        score = max(0.0, min(100.0, float(result.get("average_quality") or 0)))
        stars = max(0.5, min(5.0, floor(score / 10 + 0.5) / 2))
        if stars >= 4.5:
            label, description = "Rosa eccellente", "La rosa presenta una qualità complessiva molto alta secondo gli indicatori disponibili."
        elif stars >= 4:
            label, description = "Rosa molto competitiva", "La rosa ha una qualità complessiva alta e una base solida su cui lavorare."
        elif stars >= 3:
            label, description = "Rosa di buona qualità", "La rosa ha una buona base, con margini per migliorare alcuni elementi."
        elif stars >= 2:
            label, description = "Rosa da rinforzare", "La qualità complessiva può crescere con interventi mirati nei reparti meno forti."
        else:
            label, description = "Rosa con ampi margini di crescita", "Diversi elementi hanno indicatori contenuti: valuta rinforzi e alternative con maggiore continuità."
        departments = [(role, sum(p["quality_score"] for p in players) / len(players))
                       for role, players in result.get("by_role", {}).items() if players]
        labels = {"p": "portieri", "d": "difensori", "c": "centrocampisti", "a": "attaccanti"}
        if len(departments) > 1:
            ordered = sorted(departments, key=lambda row: row[1])
            if ordered[-1][1] - ordered[0][1] >= 2:
                description += (f" Lo score medio più alto è tra i {labels[ordered[-1][0]]};"
                                f" i {labels[ordered[0][0]]} offrono i maggiori margini di miglioramento.")
        if not result.get("complete"):
            label = "Valutazione provvisoria: rosa incompleta"
            description = "Completa i reparti per ottenere un giudizio sull'intera rosa. " + description
        return {"stars": stars, "max_stars": 5, "label": label, "description": description,
                "basis": "Le stelle riassumono lo score medio dei calciatori, basato su forma, titolarità, bonus, voti e storico."}
