#!/usr/bin/env bash
# Runs on the AI computer itself (started by setup.sh). Installs or updates Kurinji there.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
BASE=/opt/kurinji; CODE=$BASE/Solution; ZIP=/tmp/kurinji-private.zip
step() { echo; echo "-- $*"; }

step "System parts"
timedatectl set-timezone Asia/Kolkata
apt-get update -qq
apt-get install -y -qq git unzip curl ffmpeg libgl1 libglib2.0-0 >/dev/null
if ! swapon --show | grep -q swap; then fallocate -l 4G /swap && chmod 600 /swap && mkswap -q /swap && swapon /swap && echo '/swap none swap sw 0 0' >> /etc/fstab; fi
id kurinji >/dev/null 2>&1 || useradd --system --home-dir $BASE --shell /usr/sbin/nologin kurinji
mkdir -p $BASE && chown kurinji:kurinji $BASE
as() { runuser -u kurinji -- env HOME=$BASE PATH=$BASE/.local/bin:/usr/bin:/bin "$@"; }

step "The code from GitHub"
systemctl stop kurinji 2>/dev/null || true
if [ -d $CODE/.git ]; then as git -C $CODE fetch -q origin main && as git -C $CODE reset -q --hard origin/main
else as git clone -q https://github.com/sanchaymurugan22-prog/Kurinji.git $CODE; fi
as git -C $CODE log -1 --format='   %h %s'

if [ -f $ZIP ]; then
  step "Your findings and keys"
  chown kurinji $ZIP
  if [ -f $CODE/data/kurinji.db ]; then                # findings that are already online are never replaced
    as unzip -qo $ZIP '.env' 'RAG/*' -d $BASE; echo "   Keys updated. The findings that are online were kept."
  else
    as unzip -qo $ZIP -d $BASE; echo "   Copied $(ls $CODE/data/files | wc -l) files."
  fi
  rm -f $ZIP
fi
[ -f $BASE/.env ] || { echo "kurinji-private.zip was not uploaded, so there are no keys."; exit 1; }
chmod 600 $BASE/.env

step "Python"
[ -x $BASE/.local/bin/uv ] || as bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh' >/dev/null 2>&1
as uv python install -q 3.13
for ROOM in assist wild; do [ -x $BASE/Tools/$ROOM/bin/python ] || as uv venv -q --python 3.13 $BASE/Tools/$ROOM; done
step "The chat, library search and voice"
as uv pip install -q --python $BASE/Tools/assist/bin/python --torch-backend cpu -r $CODE/requirements.txt
step "The animal models"
as uv pip install -q --python $BASE/Tools/wild/bin/python --torch-backend cpu -r $CODE/cloud/packages.txt

step "Starting Kurinji, so that it always runs"
cat > /etc/systemd/system/kurinji.service <<UNIT
[Unit]
Description=Kurinji AI computer
After=network-online.target
Wants=network-online.target
[Service]
User=kurinji
WorkingDirectory=$CODE
Environment=HOME=$BASE PYTHONUTF8=1 PYTHONUNBUFFERED=1 KURINJI_CLOUD=kurinji-india
ExecStart=$BASE/Tools/assist/bin/python -m backend.app
Restart=always
RestartSec=5
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=$BASE
PrivateTmp=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable -q kurinji

step "Testing the AI with real models. They are downloaded now, so this takes some minutes"
cd $CODE
as env PYTHONUTF8=1 KURINJI_ONLINE=1 $BASE/Tools/assist/bin/python check.py || echo "   Some parts need a look. See the list above."
step "Sending everything to Firebase, and testing the real website"
systemctl start kurinji
as env PYTHONUTF8=1 KURINJI_CLOUD=kurinji-india $BASE/Tools/assist/bin/python check_web.py
for I in $(seq 60); do journalctl -u kurinji --since -20min | grep -q 'Animal models are ready' && break; sleep 5; done
journalctl -u kurinji --since -20min -o cat | grep -E 'INFO|WARNING|ERROR' | tail -12
systemctl is-active -q kurinji
