#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UNIT_DIR="${HOME}/.config/systemd/user"

mkdir -p "${UNIT_DIR}"
cp "${ROOT_DIR}/systemd/arxiv-newsletter.service" "${UNIT_DIR}/arxiv-newsletter.service"
cp "${ROOT_DIR}/systemd/arxiv-newsletter.timer" "${UNIT_DIR}/arxiv-newsletter.timer"

systemctl --user daemon-reload
systemctl --user enable --now arxiv-newsletter.timer

echo "Installed user units in ${UNIT_DIR}"
echo "Timer status:"
systemctl --user status arxiv-newsletter.timer --no-pager || true
