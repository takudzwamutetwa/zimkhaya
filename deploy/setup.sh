#!/usr/bin/env bash
# One-time server setup for Ubuntu 22.04 / 24.04. Run from the unzipped project:
#   sudo bash deploy/setup.sh zimkhaya.co.zw direct     (public IP, Cloudflare connects to port 443)
#   sudo bash deploy/setup.sh zimkhaya.co.zw tunnel     (behind home NAT / no open ports: Cloudflare Tunnel)
# The domain defaults to zimkhaya.co.zw. The admin side is set up at the end (account, two-step login, settings).
# Safe to run again: it never overwrites an existing .env, your database, or your photos.
set -euo pipefail
DOMAIN="${1:-zimkhaya.co.zw}"
MODE="${2:-direct}"
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
SRC="$(cd "$(dirname "$0")/.." && pwd)"
ROOT=/srv/zimkhaya
APP=$ROOT/app

echo "== Packages"
apt-get update -y
apt-get install -y python3 python3-venv python3-dev build-essential libjpeg-dev zlib1g-dev nginx ufw sqlite3 curl rsync

echo "== User and folders"
id zimkhaya >/dev/null 2>&1 || adduser --system --group --home $ROOT --shell /usr/sbin/nologin zimkhaya
mkdir -p $APP $ROOT/data $ROOT/media $ROOT/backups $ROOT/logs

echo "== Code (your .env, data and photos are never touched)"
rsync -a --delete --exclude '.env' --exclude 'db.sqlite3' --exclude 'media/' --exclude 'staticfiles/' --exclude 'backups/' --exclude 'venv/' --exclude '__pycache__/' "$SRC"/ $APP/

echo "== Python environment"
[ -d $ROOT/venv ] || python3 -m venv $ROOT/venv
$ROOT/venv/bin/pip install --upgrade pip
$ROOT/venv/bin/pip install -r $APP/requirements.txt

echo "== Settings file"
if [ ! -f $APP/.env ]; then
  secret=$(python3 -c "import secrets; print(secrets.token_urlsafe(60))")
  admin=office-$(python3 -c "import secrets; print(secrets.token_hex(4))")
  manage=kx-$(python3 -c "import secrets; print(secrets.token_hex(4))")
  sed -e "s#__SECRET__#$secret#" -e "s#__DOMAIN__#$DOMAIN#g" -e "s#__ADMIN_PATH__#$admin#" -e "s#__MANAGE_PREFIX__#$manage#" $APP/deploy/env.server.example > $APP/.env
  chmod 600 $APP/.env
  echo "Created $APP/.env. Staff console: /$manage/   Back office: /$admin/   (write these down)"
else
  echo "Keeping your existing .env"
fi
chown -R zimkhaya:zimkhaya $ROOT
chown root:zimkhaya $APP/.env && chmod 640 $APP/.env

echo "== Database and static files"
run() { sudo -u zimkhaya env DJANGO_SETTINGS_MODULE=config.settings.prod bash -c "cd $APP && $ROOT/venv/bin/python manage.py $*"; }
run migrate --noinput
run createcachetable
run collectstatic --noinput
run seed_locations

cat > /usr/local/bin/zk-manage <<WRAP
#!/usr/bin/env bash
cd $APP && exec sudo -u zimkhaya env DJANGO_SETTINGS_MODULE=config.settings.prod $ROOT/venv/bin/python manage.py "\$@"
WRAP
chmod +x /usr/local/bin/zk-manage

echo "== Gunicorn service"
install -m 644 $APP/deploy/systemd/zimkhaya.service /etc/systemd/system/zimkhaya.service
systemctl daemon-reload
systemctl enable --now zimkhaya
systemctl restart zimkhaya

echo "== nginx ($MODE)"
install -m 644 $APP/deploy/nginx/zimkhaya-locations.conf /etc/nginx/snippets/zimkhaya-locations.conf
rm -f /etc/nginx/sites-enabled/default
sed "s#__DOMAIN__#$DOMAIN#g" $APP/deploy/nginx/zimkhaya-$MODE.conf > /etc/nginx/sites-available/zimkhaya
ln -sf /etc/nginx/sites-available/zimkhaya /etc/nginx/sites-enabled/zimkhaya
chmod +x $APP/deploy/cloudflare-ips.sh
mkdir -p /etc/ssl/cloudflare

echo "== Firewall"
ufw allow OpenSSH >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw --force enable >/dev/null

if [ "$MODE" = "direct" ] && [ ! -f /etc/ssl/cloudflare/$DOMAIN.pem ]; then
  echo
  echo "STOP: save your Cloudflare Origin certificate as /etc/ssl/cloudflare/$DOMAIN.pem and the key as $DOMAIN.key"
  echo "(chmod 600 the key), then run:  sudo bash $APP/deploy/cloudflare-ips.sh direct"
else
  $APP/deploy/cloudflare-ips.sh "$MODE"
fi

echo "== Scheduled jobs"
sed "s#__MODE__#$MODE#" $APP/deploy/cron/zimkhaya > /etc/cron.d/zimkhaya
chmod 644 /etc/cron.d/zimkhaya

echo "== Admin side"
CRED=/root/zimkhaya-credentials.txt
if [ -f $CRED ]; then
  echo "Admin already set up (details in $CRED). Skipping."
else
  ADMIN_USER="${ADMIN_USER:-}"
  ADMIN_EMAIL="${ADMIN_EMAIL:-}"
  [ -n "$ADMIN_USER" ] || read -r -p "Admin username [admin]: " ADMIN_USER
  ADMIN_USER="${ADMIN_USER:-admin}"
  [ -n "$ADMIN_EMAIL" ] || read -r -p "Admin email [fortuneforex23@gmail.com]: " ADMIN_EMAIL
  ADMIN_EMAIL="${ADMIN_EMAIL:-fortuneforex23@gmail.com}"
  ADMIN_PASS="${ADMIN_PASSWORD:-$(python3 -c "import secrets; print(secrets.token_urlsafe(18))")}"
  sudo -u zimkhaya env DJANGO_SETTINGS_MODULE=config.settings.prod DJANGO_SUPERUSER_PASSWORD="$ADMIN_PASS" \
    bash -c "cd $APP && $ROOT/venv/bin/python manage.py createsuperuser --noinput --username '$ADMIN_USER' --email '$ADMIN_EMAIL'"
  zk-manage shell <<PY
from apps.core.models import SiteSettings
s = SiteSettings.load()
s.admin_email = "$ADMIN_EMAIL"
s.admin_whatsapp = "263713792936"
s.save()
PY
  TOTP_OUT=$(zk-manage enroll_2fa "$ADMIN_USER")
  # Two-step login is on from the start, because the admin now has an authenticator key.
  sed -i 's/^MANAGE_REQUIRE_2FA=.*/MANAGE_REQUIRE_2FA=1/' $APP/.env
  MANAGE_PREFIX=$(grep '^MANAGE_PREFIX=' $APP/.env | cut -d= -f2)
  ADMIN_PATH=$(grep '^DJANGO_ADMIN_PATH=' $APP/.env | cut -d= -f2)
  umask 077
  {
    echo "ZimKhaya admin details, created $(date -u +%F). Store these in a password manager, then delete this file."
    echo
    echo "Staff console : https://$DOMAIN/$MANAGE_PREFIX/"
    echo "Back office   : https://$DOMAIN/$ADMIN_PATH"
    echo "Username      : $ADMIN_USER"
    echo "Password      : $ADMIN_PASS"
    echo
    echo "$TOTP_OUT"
  } > $CRED
  systemctl restart zimkhaya
  echo "Admin created. Details saved to $CRED (readable by root only)."
fi

echo "== Final check"
zk-manage go_live_check || true

echo
echo "Done. Remaining by hand:"
echo "  1. Read $CRED, add the authenticator key to your phone, store the password, then delete the file."
echo "  2. In the back office (Core > Site settings) set the contact fee and EcoCash merchant number. The WhatsApp number (+263 71 379 2936) is already set."
echo "  3. Fill in the email settings in $APP/.env (EMAIL_HOST and the rest), then: sudo systemctl restart zimkhaya"
