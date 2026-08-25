#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
unit_dir="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"
service_source="${project_dir}/deploy/systemd/fantagent-prediction-cycle.service"
timer_source="${project_dir}/deploy/systemd/fantagent-prediction-cycle.timer"
service_target="${unit_dir}/fantagent-prediction-cycle.service"
timer_target="${unit_dir}/fantagent-prediction-cycle.timer"

mkdir -p "${unit_dir}"
sed "s|@PROJECT_DIR@|${project_dir}|g" "${service_source}" > "${service_target}"
cp "${timer_source}" "${timer_target}"

systemctl --user daemon-reload
systemctl --user enable --now fantagent-prediction-cycle.timer
systemctl --user list-timers fantagent-prediction-cycle.timer
