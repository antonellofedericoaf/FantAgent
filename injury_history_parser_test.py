from app.collectors.diretta.injury_parser import (
    InjuryHistoryParser,
)
from datetime import date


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

current = InjuryHistoryParser.filter_period(
    rows,
    from_date="2026-07-01",
    to_date="2027-06-30",
)
assert len(current) == 1
assert current[0].start_date == "2026-07-01"

with_previous = InjuryHistoryParser.filter_period(
    rows,
    from_date="2025-07-01",
    to_date="2027-06-30",
)
assert len(with_previous) == 2

date_boundaries = InjuryHistoryParser.filter_period(
    rows,
    from_date=date(2026, 7, 1),
    to_date=date(2027, 6, 30),
)
assert len(date_boundaries) == 1
assert date_boundaries[0].start_date == "2026-07-01"
