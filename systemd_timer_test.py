from pathlib import Path


root = Path(__file__).parent
service = (
    root
    / "deploy/systemd/fantagent-prediction-cycle.service"
).read_text(encoding="utf-8")
timer = (
    root
    / "deploy/systemd/fantagent-prediction-cycle.timer"
).read_text(encoding="utf-8")
installer = (
    root / "scripts/install_prediction_timer.sh"
).read_text(encoding="utf-8")

assert "prediction-cycle --within-hours 72 --apply" in service
assert "TimeoutStartSec=30min" in service
assert "OnCalendar=*-*-* 06:00:00" in timer
assert "Persistent=true" in timer
assert "RandomizedDelaySec=10min" in timer
assert "enable --now" in installer

print("[OK] systemd prediction timer")
