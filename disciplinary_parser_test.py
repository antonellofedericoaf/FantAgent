from app.collectors.legaseriea.disciplinary_parser import (
    DisciplinaryParser,
)


text = """
Le decisioni del Giudice Sportivo riguardanti le gare valide
per la 29ª giornata di Serie A Enilive 2025/2026.
A seguito delle decisioni del Giudice Sportivo è stato
squalificato per due giornate Durosinmi (Pisa).
Sono stati squalificati per un turno di campionato
Obert (Cagliari), Wesley (Roma), Delprato (Parma).
Entrano nella lista dei diffidati Kabasele (Udinese).
Sono stati inoltre squalificati gli allenatori.
"""

result = DisciplinaryParser().parse(text)
assert result["season"] == "2025-2026"
assert result["matchday"] == 29
assert {
    (row.player_name, row.team_name, row.matches)
    for row in result["suspensions"]
} == {
    ("Durosinmi", "Pisa", 2),
    ("Obert", "Cagliari", 1),
    ("Wesley", "Roma", 1),
    ("Delprato", "Parma", 1),
}

print("[OK] disciplinary parser")
