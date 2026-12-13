# 12. Hosting ZimKhaya on your own server behind Cloudflare

Visitors reach Cloudflare. Cloudflare reaches your server. nginx serves photos and passes everything else to gunicorn (Django).

```
visitor -> Cloudflare (HTTPS, WAF) -> your server: nginx -> gunicorn -> Django + SQLite
```

Everything below is scripted in `deploy/`. These files are new; none of your existing files are replaced.

## 0. Pick a mode

| | direct | tunnel |
|---|---|---|
| Use when | The server has a public IP and you can open port 443 | The server is at home or behind NAT, or you do not want any open port |
| Cloudflare reaches you by | An A record to your IP, port 443 | `cloudflared` on the server dials out to Cloudflare |
| Certificate on the server | Cloudflare Origin CA certificate | None needed |

If you are unsure, use **tunnel**. It also hides your server's IP.

## 1. Cloudflare dashboard (do these once)

**SSL/TLS**
- Encryption mode: **Full (strict)** (direct mode). Tunnel mode: Full is fine.
- Edge Certificates: Always Use HTTPS **on**, Minimum TLS **1.2**. Leave HSTS off in Cloudflare; Django already sends it.
- Direct mode: SSL/TLS, Origin Server, **Create Certificate** (15 years). Save the certificate as `/etc/ssl/cloudflare/zimkhaya.co.zw.pem` and the private key as `/etc/ssl/cloudflare/zimkhaya.co.zw.key` on the server, then `chmod 600` the key.

**Things that break ZimKhaya if left on.** The site's security policy allows only its own scripts, so Cloudflare features that inject code get blocked and can break pages:
- Speed, Optimization: **Rocket Loader off**, **Auto Minify off** (older plans), **Mirage off**.
- Scrape Shield: **Email Address Obfuscation off**.
- Web Analytics: turn **off** automatic beacon injection.

**Caching**
- Do not add a "Cache Everything" rule. HTML pages carry private request links and must never be cached. The defaults are right: static files and photos cache, pages do not.

**Security**
- Security, WAF, Rate limiting rules. Suggested (adjust to your plan's limits):
  - `/account/login/` and `/account/join/`: 10 requests per minute per IP, block 10 minutes.
  - Your staff console path (the `MANAGE_PREFIX` from `.env`) and Django back office path: 10 per minute per IP.
  - `/listings/*/request/`: 10 per minute per IP.
  The app has its own limits too; Cloudflare stops floods before they reach the server.
- Bot Fight Mode: on.

**DNS**
- Direct mode: `A  @  -> your server's public IP` (orange cloud, proxied) and `CNAME  www -> @` (proxied).
- Tunnel mode: create the tunnel (below); Cloudflare adds the proxied CNAME for you.

## 2. Server

Ubuntu 22.04 or 24.04, with SSH access.

```
unzip zimkhaya-full.zip -d zimkhaya && cd zimkhaya      # plus this deploy kit unzipped on top
sudo bash deploy/setup.sh zimkhaya.co.zw direct        # or: tunnel
```

The script installs packages, creates a `zimkhaya` user, puts the code in `/srv/zimkhaya/app`, builds the Python environment, writes a fresh `.env` with random secrets (only if none exists), runs migrations, starts gunicorn under systemd, configures nginx, enables the firewall, and installs the daily jobs and backups.

Data lives **outside** the code folder: database in `/srv/zimkhaya/data`, photos in `/srv/zimkhaya/media`, backups in `/srv/zimkhaya/backups`.

**Direct mode:** if the script stops asking for the origin certificate, save the two files from step 1, then run `sudo bash /srv/zimkhaya/app/deploy/cloudflare-ips.sh direct`. This also limits port 443 to Cloudflare's addresses.

**Tunnel mode:** in Cloudflare, Zero Trust, Networks, Tunnels, create a tunnel, install the connector on the server with the command shown (it ends with `service install <token>`), then add a Public Hostname: `zimkhaya.co.zw` and `www.zimkhaya.co.zw`, service **HTTP**, URL `127.0.0.1:8080`.

## 3. Admin side (done by the script)

At the end of `setup.sh` you are asked for an admin username and email. The script then:
- creates the admin account with a random strong password,
- sets the admin email (fortuneforex23@gmail.com by default) and the WhatsApp number (+263 71 379 2936) in Site settings,
- enrols the authenticator app and switches two-step login on for the staff console,
- writes the staff console address, back office address, password and authenticator key to `/root/zimkhaya-credentials.txt` (root only).

Read that file, add the key to your phone, store the password in a password manager, then delete the file.
You can pre-answer the prompts: `ADMIN_USER=takudzwa ADMIN_EMAIL=you@example.com sudo -E bash deploy/setup.sh zimkhaya.co.zw tunnel`.

Still by hand, because only you know the values: in **Core, Site settings** set the contact fee and EcoCash merchant number; in `.env` fill in the email settings.

## 4. Why the visitor's IP is right

Cloudflare sends the real visitor address in `CF-Connecting-IP`. nginx trusts that header only from Cloudflare's ranges (refreshed weekly by cron) and passes it on, so the app's rate limits and login lockouts count the visitor, not Cloudflare. `.env` has `NUM_PROXIES=1` to match.

## 5. Updating

Unzip the new release somewhere, then from inside it: `sudo bash deploy/update.sh`. It takes a backup, swaps the code, runs migrations, and restarts. `.env`, the database, photos and backups are never touched.

## 6. Day to day

| Task | Command |
|---|---|
| Logs | `sudo journalctl -u zimkhaya -f` |
| Restart | `sudo systemctl restart zimkhaya` |
| Run a job by hand | `sudo zk-manage run_daily` |
| Back up now | `sudo zk-manage backup_site` |
| Copy backups off the server | `rsync -av server:/srv/zimkhaya/backups/ ./backups/` (do this weekly; a backup on the same disk is not a backup) |

## 7. Quick test

```
curl -I https://zimkhaya.co.zw/          # 200, header "cf-ray" present, no "server: nginx" version leak needed
curl -I http://YOUR_SERVER_IP/             # direct mode: must fail or be refused (only Cloudflare may connect)
```
Then in a browser: browse a listing, create an owner account, send a request on one of its listings, accept it, and confirm a test payment in the staff console.
