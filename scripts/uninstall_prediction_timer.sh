#!/usr/bin/env bash
set -euo pipefail

unit_dir="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"

systemctl --user disable --now fantagent-prediction-cycle.timer || true
rm -f \
  "${unit_dir}/fantagent-prediction-cycle.timer" \
  "${unit_dir}/fantagent-prediction-cycle.service"
systemctl --user daemon-reload
