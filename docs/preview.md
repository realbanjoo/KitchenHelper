# Preview on demand (no terminal needed)

Tap one button and get a live copy of the app on a temporary Hetzner server. It is reused if it is
already running, and deleted by itself after an hour with no visits. Next time you tap the button
you get a fresh one.

## One-time setup (works from a phone browser)

1. **Make a Hetzner project just for previews.** In the Hetzner Cloud console create a new project
   (for example "kitchenhelper-preview"). An API token only works inside the project it was made
   in, so this keeps your other servers out of reach.
2. In that project: Security → API tokens → Generate API token → **Read & Write**. Copy it.
3. On GitHub, open the repository → Settings → Secrets and variables → Actions → **New repository
   secret**. Name: `HCLOUD_TOKEN`. Value: the token. Save.
   The token is stored encrypted, GitHub never shows it again, and only the preview workflows read it.
6. The workflows only show up in GitHub once they are on the default branch (`main`), so merge the
   branch that adds them.

4. **Optional: load the catalog from your private repository.** Create a fine-grained GitHub token
   (GitHub → Settings → Developer settings → Fine-grained tokens): only repository
   `kitchen-catalog`, permission Contents → Read-only. Add it as a second repository secret named
   `KH_CATALOG_GITHUB_TOKEN`. Without it, previews use the catalog bundled with the app.
   The run summary has a "Catalog loading" section showing what happened.

5. **Optional, recommended: choose an admin password once.** Add a third repository secret named
   `PREVIEW_ADMIN_PASSWORD` (at least 12 characters; letters, digits and `_ . / : @ + = ! % ^ * ( ) ~ -`
   only). Previews then always use it, and the forced password change is switched off for them.
   Use a password you use nowhere else: previews are plain HTTP on an IP address. Without this
   secret a random temporary password is made for each new server.

You never type the tokens again.

## Using it

**Save this link to your phone's home screen** (Share → Add to Home Screen) so it is one tap away:
`https://github.com/realbanjoo/KitchenHelper/actions/workflows/preview.yml`

1. Open the link → **Run workflow**. Under **Use workflow from**, pick the branch to preview
   (the default is `main`). Optionally type a **name**; the default is the branch name.
2. Tap Run. A minute or two later (a few minutes for a brand-new server) the title of the second job
   reads "Preview at http://IP:PORT · catalog OK · …". Open that address.
3. Sign in as `admin@preview.example.org` with the password you saved as `PREVIEW_ADMIN_PASSWORD`
   (or, without that secret, the temporary one in the run's Summary, shown in a browser).

**Several previews at once.** Each name gets its own folder, its own database and its own port on
the same server: the first is `http://IP:8001`, the next `http://IP:8002`, and so on. Run Preview
on another branch and both keep running. Run it again on the same branch to redeploy that branch
only; its data and port are kept.

**When the server is deleted.** Only when *every* preview on it has had no visits for an hour (and
none was deployed in the last hour). One busy preview keeps them all alive. The Preview job watches
this; a cleanup job also checks every six hours as a safety net.

**Remove everything now.** Actions → **Preview cleanup** → Run workflow. Run by hand it deletes the
server and every preview on it at once (the scheduled run only removes it when all are idle).

## The admin password

The password you saved as `PREVIEW_ADMIN_PASSWORD` is set on the admin account **on every deploy**,
including on a server that already has the account. (Before this was fixed, changing the secret
had no effect on a reused server, because the app only creates the admin once.)

- Change the secret in GitHub, then run Preview again for that branch. The new password works as
  soon as the run finishes.
- The email is always `admin@preview.example.org`; it is case-insensitive.
- If you typed it wrong several times, sign-in pauses for a few minutes (a rate limit). Wait a
  few minutes and try again.
- Without the secret, the first password is random and you must change it at the first sign-in; a
  later deploy keeps whatever you chose. To get a clean slate, run **Preview cleanup** and then
  Preview again.

## What to know

- **Throwaway data.** Everything on a preview server is deleted with it. Previews are never for real
  household data.
- **Plain HTTP on an IP address and a port.** Fine for looking around; do not reuse a password you
  care about. Up to 99 previews fit by port (8001 to 8099), but the server (2 cores, 4 GB) is
  comfortable with a handful.
- **Cost.** Hetzner bills servers by the hour, so previews cost cents. One server is shared by all
  previews. GitHub Actions minutes are used while the watcher waits for the idle hour; the free
  allowance of a private repository is 2,000 minutes a month.
- **If a deploy fails**, only that preview is affected; the others keep running. The server is only
  replaced when it cannot be reached at all.
- **If the idle deletion fails** (for example GitHub is down), the cleanup job removes the server
  within six hours. To remove it by hand, delete the server named `kitchenhelper-preview` in the
  Hetzner console.
- **If the token is wrong**, the run fails with a short message naming the problem; it never prints
  the token.
- **First connection to a new server trusts its SSH key** (Hetzner offers no way to read it first).
  The server is throwaway and holds no real data.
- **Servers made before the multi-preview layout** are replaced automatically on the next run.

## How it works

The tool is its own repository, [realbanjoo/preview-hetzner](https://github.com/realbanjoo/preview-hetzner),
shared with any other app. This repository only holds:

- `preview.toml`: name (`kitchenhelper`), compose service, health path, port and image variables,
  and the random secrets to make. Its README lists every setting.
- `deploy/preview/prepare.sh`, `summary.sh`, `report.sh` and `catalog_report.py`: the
  KitchenHelper-specific parts (admin password secret, catalog source, catalog verdict). They run
  on the preview server.
- `.github/workflows/preview.yml` and `preview-sweep.yml`: two short callers of the tool's
  reusable workflows.

Each preview is copied to `/opt/kitchenhelper/<name>/src` and started as its own Docker Compose
project (`kitchenhelper-<name>`, so its own volumes and database) on its own port. The tool writes
a throwaway `.env` with fresh random secrets on the first run for that name, and applies the saved
settings on every run. A preview counts as idle when its web log shows no requests (other than
health checks and static files) for an hour and it was not deployed in the last hour.

**Settings are passed to the tool as the `PREVIEW_ENV` block** in `preview.yml`
(`NAME=value` lines built from your GitHub secrets). Your secrets keep their names:
`HCLOUD_TOKEN`, `KH_CATALOG_GITHUB_TOKEN`, `PREVIEW_ADMIN_PASSWORD`.

**The tool repository is private**, so it must allow this one to use it: in `preview-hetzner`,
Settings, Actions, General, Access, choose "Accessible from repositories owned by the user".

## Checking the private catalog

With `KH_CATALOG_GITHUB_TOKEN` saved, the preview should load the catalog from your private
repository. The second job's title ends in `catalog OK` when it did (116 foods, 23 tools,
loaded from GitHub). `catalog CHECK LOG` means something is off: open the first job's log, the
line starting `Catalog:` says what (for example "GitHub refused the token", or "not from GitHub"
when the bundled copy was used instead).
