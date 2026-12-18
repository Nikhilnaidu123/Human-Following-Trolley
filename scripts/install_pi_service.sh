#!/usr/bin/env bash
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
    echo "Run this installer with sudo: sudo bash scripts/install_pi_service.sh" >&2
    exit 1
fi

APP_USER="${SUDO_USER:-}"
if [[ -z "$APP_USER" || "$APP_USER" == "root" ]]; then
    echo "Run this with sudo from the Raspberry Pi account that should run the trolley." >&2
    exit 1
fi

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
case "$PROJECT_DIR" in
    *[[:space:]]*)
        echo "Move the project to a path without spaces before installing the service." >&2
        exit 1
        ;;
esac

VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PYTHON" ]]; then
    echo "Python environment not found at $VENV_PYTHON. Create it and install requirements first." >&2
    exit 1
fi
cd "$PROJECT_DIR"

APP_HOME="$(getent passwd "$APP_USER" | cut -d: -f6)"
if [[ -z "$APP_HOME" ]]; then
    echo "Could not find the home directory for user '$APP_USER'." >&2
    exit 1
fi
case "$APP_HOME" in
    *[[:space:]]*)
        echo "The service user's home directory must not contain spaces." >&2
        exit 1
        ;;
esac
if ! getent group video >/dev/null; then
    echo "The Raspberry Pi video group was not found; camera permissions cannot be configured." >&2
    exit 1
fi

"$VENV_PYTHON" -c '
import json
from pathlib import Path
config = json.loads(Path("config.json").read_text(encoding="utf-8"))
model = Path(config["model"])
model_path = model if model.is_absolute() else Path.cwd() / model
if not model_path.is_file():
    raise SystemExit(f"YOLO model file not found: {model_path}")
'

SERVICE_FILE="/etc/systemd/system/human-following-trolley.service"
cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Human Following Trolley (headless safe dry run)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
SupplementaryGroups=video
WorkingDirectory=$PROJECT_DIR
Environment=HOME=$APP_HOME
Environment=PYTHONUNBUFFERED=1
ExecStart=$VENV_PYTHON -m src.main --no-motor --headless
Restart=on-failure
RestartSec=5
KillSignal=SIGINT
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now human-following-trolley.service
echo "Automatic startup enabled. Check with: sudo systemctl status human-following-trolley"
