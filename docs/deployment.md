# Deploying KitchenHelper

KitchenHelper runs from one Docker Compose file on any machine that has Docker: a private VM, a
friend's VM or a cloud host. Everything it stores (database and backups) lives in two Docker
volumes, so moving it later is a copy of one backup file.

## Before you start

- A Linux machine with **Docker** and **Docker Compose** (version 2 or later).
- About 1 GB of memory and 1 GB of disk is plenty for a few households.
- For access from the internet: a domain name pointing at the machine (see HTTPS below).

## 1. Get the code and create your settings

```bash
git clone <this repository> kitchenhelper
cd kitchenhelper
cp .env.example .env
```

Edit `.env`. The settings that matter on day one:

| Setting | What to put |
|---------|-------------|
| `KH_SECRET_KEY` | At least 50 random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `KH_ALLOWED_HOSTS` | The host names people will use, comma separated (for example `kitchen.example.org`) |
| `KH_ADMIN_EMAIL` | The first admin's email address |
| `KH_ADMIN_NAME` | Their display name |
| `KH_ADMIN_PASSWORD` | A first password (at least 10 characters, not common). It must be changed at first sign-in |
| `KH_TIME_ZONE` | For example `Europe/Paris`; the nightly backup runs at `KH_BACKUP_HOUR` in this zone |

Never commit `.env`; it is already ignored by git. Every setting is described in `.env.example`.

## 2. Start it

```bash
docker compose up -d
docker compose ps          # web and backup should be running; web becomes "healthy"
```

The first start builds the image, creates the database, creates the first admin and, if you
configured a catalog source, loads the starter catalog. Follow it with `docker compose logs -f web`.

## 3. First sign-in

1. Open `http://<your machine>:8000` and sign in with `KH_ADMIN_EMAIL` and `KH_ADMIN_PASSWORD`.
2. You are asked to choose a new password. Do that.
3. **Remove `KH_ADMIN_PASSWORD` from `.env`** (then `docker compose up -d` again). It is only used
   while no admin exists, and keeping a password in a file is a risk.
4. Create a household, create an invite link, and send it to a friend. Links work once and expire
   after 24 hours. People can only sign up through an invitation link; admins can also create accounts
   in the admin site (`/admin/`).

## HTTPS

Passwords travel over the network, so use HTTPS for anything outside your home network.

**With the bundled proxy (Caddy)** - the machine must be reachable on ports 80 and 443 and
`KH_DOMAIN` must point at it:

```bash
# in .env
KH_DOMAIN=kitchen.example.org
KH_ALLOWED_HOSTS=kitchen.example.org
KH_CSRF_TRUSTED_ORIGINS=https://kitchen.example.org
KH_HTTPS=true
KH_BEHIND_PROXY=true
KH_BIND=127.0.0.1
```

```bash
docker compose --profile https up -d
```

Caddy gets and renews the certificate by itself.

**With a proxy you already run:** forward to `127.0.0.1:8000`, pass `X-Forwarded-For` and
`X-Forwarded-Proto`, and set `KH_HTTPS=true`, `KH_BEHIND_PROXY=true` and `KH_CSRF_TRUSTED_ORIGINS`.

## Email (password reset)

Set `KH_EMAIL_HOST`, `KH_EMAIL_PORT`, `KH_EMAIL_HOST_USER`, `KH_EMAIL_HOST_PASSWORD` and
`KH_DEFAULT_FROM_EMAIL` to an SMTP account. Many VM providers block direct email sending, so use a
mail service you already have (a relay account) instead of the VM itself.

Until email works, an admin can give a user a password reset link by hand: in `/admin/`, open
**Users**, tick the user, and choose **Show a password reset link**.

## Updating

```bash
git pull
docker compose up -d --build
```

The database is upgraded automatically at start-up. Take a backup first if you want to be careful:
`docker compose exec web python manage.py backup_db`.

## If something goes wrong

| Symptom | Check |
|---------|-------|
| `web` keeps restarting | `docker compose logs web`. A missing `KH_SECRET_KEY`, `KH_ALLOWED_HOSTS` or first-admin setting is named in the message |
| "Bad Request (400)" in the browser | The address you used is not in `KH_ALLOWED_HOSTS` |
| Forms fail with a CSRF error over HTTPS | Set `KH_CSRF_TRUSTED_ORIGINS=https://your.domain` |
| Catalog is empty | See "The catalog repository" in [operations.md](operations.md) |

## Moving to another machine

Take a backup, copy it to the new machine, install as above, then restore it. The steps are in
[operations.md](operations.md#restoring-onto-another-machine).
