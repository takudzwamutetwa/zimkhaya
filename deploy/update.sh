#!/usr/bin/env bash
# Deploy a new version: unzip the new release, then run  sudo bash deploy/update.sh  from inside it.
# Replaces code only. Your .env, database, photos and backups stay exactly as they are.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
SRC="$(cd "$(dirname "$0")/.." && pwd)"
ROOT=/srv/zimkhaya; APP=$ROOT/app
zk-manage backup_site
rsync -a --delete --exclude '.env' --exclude 'db.sqlite3' --exclude 'media/' --exclude 'staticfiles/' --exclude 'backups/' --exclude 'venv/' --exclude '__pycache__/' "$SRC"/ $APP/
$ROOT/venv/bin/pip install -r $APP/requirements.txt
chown -R zimkhaya:zimkhaya $APP
chown root:zimkhaya $APP/.env
zk-manage migrate --noinput
zk-manage collectstatic --noinput
systemctl restart zimkhaya
echo "Updated."
