from unittest.mock import patch

from app.services.probable_lineup_service import (
    ProbableLineupService,
)


rows = []
for position, count in (
    ("goalkeeper", 2),
    ("defender", 6),
    ("midfielder", 5),
    ("forward", 5),
):
    for index in range(count):
        rows.append({
            "player_id": len(rows) + 1,
            "player": f"{position}-{index}",
            "position": position,
            "starter_probability": 90 - index,
            "confidence": 100,
            "current_status": "active",
        })

rows[0]["current_status"] = "injured"

with patch(
    "app.services.probable_lineup_service."
    "DepthChartService.build",
    return_value=rows,
):
    result = ProbableLineupService().select(
        "Napoli",
        formation="4-3-3",
    )

assert len(result["starters"]) == 11
assert result["shortages"] == {}
assert "goalkeeper-0" not in {
    row["player"]
    for row in result["starters"]
}
assert "goalkeeper-1" in {
    row["player"]
    for row in result["starters"]
}
