from app.services.diretta_lineup_service import (
    DirettaLineupParser,
    DirettaLineupService,
    LineupUnavailableError,
)


PAYLOAD = (
    "LB÷Formazioni iniziali¬LGT÷1¬LC÷1¬~"
    "LH÷0¬LP÷starter-home¬LI÷Titolare Casa¬"
    "NU÷/giocatore/titolare-casa/starter-home/¬~"
    "LC÷2¬~"
    "LH÷0¬LP÷starter-away¬LI÷Titolare Ospite¬"
    "NU÷/giocatore/titolare-ospite/starter-away/¬~"
    "LB÷Panchina¬LGT÷1¬LC÷1¬~"
    "LH÷11¬LP÷bench-home¬LI÷Riserva Casa¬"
    "NU÷/giocatore/riserva-casa/bench-home/¬~"
)

players = DirettaLineupParser().parse(PAYLOAD)

assert len(players) == 3
assert players[0].external_id == "starter-home"
assert players[0].starter is True
assert players[0].team_side == 1
assert players[1].starter is True
assert players[1].team_side == 2
assert players[2].starter is False
assert players[2].team_side == 1

assert issubclass(LineupUnavailableError, ValueError)
print("[OK] parser formazioni iniziali Diretta")
