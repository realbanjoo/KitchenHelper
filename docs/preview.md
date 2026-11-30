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

1. Open the link → **Run workflow** → Run.
2. Open the run. The address is in the title of the second job ("Preview at http://... · catalog OK"), which
   the GitHub mobile app shows. The first job's log also has it, and in a browser the run page has
   a notice and a Summary with the address and, if you did not save one, the temporary password. After a few minutes (a minute or two if the server is reused), its **summary**
   shows the address to open and the temporary admin password. It appears as soon as the server is ready (the first job finishes), while a second job keeps watching for idleness.
3. Sign in as the admin, choose your own password, and explore.
4. When you stop visiting, the server is deleted after an hour. A cleanup job also runs every six
   hours as a safety net.

Run it again to redeploy the latest code to a running preview. Pick another branch in the "Use
workflow from" box to preview that branch.

## What to know

- **Throwaway data.** Everything on a preview server is deleted with it. Previews are never for real
  household data.
- **Plain HTTP on an IP address.** Fine for looking around; do not reuse a password you care about.
- **Cost.** Hetzner bills servers by the hour, so a preview costs cents. The cheapest suitable
  server type (2 cores, 4 GB) is picked at run time. GitHub Actions minutes are used while the
  workflow waits for the idle hour; the free allowance of a private repository is 2,000 minutes a
  month, so a few previews a month fit comfortably.
- **If the idle deletion fails** (for example GitHub is down), the cleanup job removes the server
  within six hours. To remove it by hand, delete the server named `kitchenhelper-preview` in the
  Hetzner console.
- **If the token is wrong**, the run fails with a short message naming the problem; it never prints
  the token.
- **First connection to a new server trusts its SSH key** (Hetzner offers no way to read it first).
  The server is throwaway and holds no real data.

## How it works

`previewctl/` talks to the Hetzner API. A new server gets Docker from Hetzner's `docker-ce` image
and an SSH key worked out from the token, so there is no second secret to store. The project is
copied over, `deploy/preview/remote_up.sh` writes a throwaway `.env` with fresh random secrets on
the first run and builds the image, and the server is considered idle when the web log shows no
requests (other than health checks and static files) for an hour.

## Checking the private catalog

With `KH_CATALOG_GITHUB_TOKEN` saved, the preview should load the catalog from your private
repository. The second job's title ends in `catalog OK` when it did (116 ingredients, 23 tools,
loaded from GitHub). `catalog CHECK LOG` means something is off: open the first job's log, the
line starting `Catalog:` says what (for example "GitHub refused the token", or "not from GitHub"
when the bundled copy was used instead).
