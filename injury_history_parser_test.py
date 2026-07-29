from app.collectors.diretta.injury_parser import (
    InjuryHistoryParser,
)


html = """
<div class="injuryTable">
  <div class="injuryTable__row injuryTable__row--main"></div>
  <div class="injuryTable__row">
    <span class="injuryTable__date">12.01.2026</span>
    <span class="injuryTable__date">24.01.2026</span>
    <span class="injuryTable__typeInfo">Infortunio alla spalla</span>
  </div>
  <div class="injuryTable__row">
    <span class="injuryTable__date">01.07.2026</span>
    <span class="injuryTable__date">-</span>
    <span class="injuryTable__typeInfo">Infortunio al ginocchio</span>
  </div>
</div>
"""

rows = InjuryHistoryParser().parse(html)

assert len(rows) == 2
assert rows[0].start_date == "2026-01-12"
assert rows[0].end_date == "2026-01-24"
assert rows[0].injury_type == "Infortunio alla spalla"
assert rows[1].end_date is None
