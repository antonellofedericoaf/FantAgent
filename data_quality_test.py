from app.services.data_quality_service import (
    DataQualityService,
)


assert (
    DataQualityService._canonical_name("Meret Alex")
    == DataQualityService._canonical_name("Alex Meret")
)
assert (
    DataQualityService._canonical_name("Højlund Rasmus")
    != DataQualityService._canonical_name("Rasmus Hojlund")
)


class Player:
    def __init__(self, name):
        self.name = name


groups = DataQualityService._duplicates([
    Player("Meret Alex"),
    Player("Alex Meret"),
    Player("Politano Matteo"),
])

assert groups == [["Alex Meret", "Meret Alex"]]
