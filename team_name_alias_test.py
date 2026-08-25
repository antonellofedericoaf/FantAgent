from app.normalization.team_names import canonical_team_name, same_team

PAIRS = (
    ("Manchester Utd (Eng)", "Manchester United"),
    ("Nizza (Fra)", "Nice"),
    ("Union Berlino (Ger)", "1. FC Union Berlin"),
    ("Al-Ula", "Al Ula"),
    ("St. Liege (Bel)", "Standard Liege"),
    ("St. Etienne (Fra)", "Saint-Étienne"),
    ("St. Etienne (Fra)", "Saint-\u00c3\u0089tienne"),
    ("Basilea (Sui)", "Basel"),
    ("Aris (Gre)", "Aris Thessaloniki"),
    ("Augusta (Ger)", "FC Augsburg"),
    ("Barcellona (Esp)", "FC Barcelona"),
    ("Brest (Fra)", "Stade Brestois"),
    ("Magonza (Ger)", "1. FSV Mainz 05"),
    ("Al-Ahli Dubai (Uae)", "Shabab Al-Ahli Dubai"),
)

for first, second in PAIRS:
    assert same_team(first, second), (first, second)

assert canonical_team_name("Milan U23 (Ita)") == "milan u23"
print("[OK] team name aliases")
