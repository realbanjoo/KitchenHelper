# Running KitchenHelper

## The catalog repository

The food and tool catalog and the recipes is loaded when the app
starts from CSV files in a **private GitHub repository** that you own. The app always reads the
latest version. It only adds entries that are new; it never changes what an admin edited.

### Create it

1. Create a new **private** repository on GitHub (any name).
2. Copy everything from the `starter-catalog/` folder of this project into it: the six CSV files
   (`foods.csv`, `tools.csv`, `recipes.csv`, `recipe_ingredients.csv`, `recipe_steps.csv`,
   `recipe_tools.csv`) and the README. Commit and push.
3. `foods.csv` is read first, then `tools.csv`, then the recipe files. The files must be in the current format (every column of `starter-catalog/README.md`): an older file is refused with a message naming the missing column. When a release adds a column (`essential` was added to `foods.csv` this way), copy the new `starter-catalog/` files into your repository again.

### Give the app read-only access

1. On GitHub: **Settings, Developer settings, Personal access tokens, Fine-grained tokens, Generate**.
2. Resource owner: you. **Repository access: only select repositories**, and pick just the catalog repository.
3. Permissions: **Repository permissions, Contents: Read-only**. Nothing else.
4. Set an expiry (for example one year) and note the date; an expired token only stops catalog
   loading, never the app.
5. Put it in `.env`:

```bash
KH_CATALOG_GITHUB_REPO=your-name/your-catalog-repo
KH_CATALOG_GITHUB_PATH=            # folder inside the repo; empty if the files are at the top
KH_CATALOG_GITHUB_REF=             # empty = the default branch (the latest version)
KH_CATALOG_GITHUB_TOKEN=github_pat_...
```

Then `docker compose up -d`. To load the catalog without restarting, sign in as an admin, open
`/admin/`, go to **Ingredients** and press **Fetch the starter catalog now**.

To try the app without GitHub, set `KH_CATALOG_DIR=/app/starter-catalog` instead (the image includes the starter files).

### If loading fails

The app starts anyway, without the catalog. The reason is in `docker compose logs web` and is never
the token itself. GitHub answers 404 when a token cannot see a private repository, so "not found"
usually means the token or the repository name is wrong.

An admin can also upload a CSV file under **Ingredients, Import CSV** (and the same for tools).
A file with any error changes nothing.

### Curating what households add

Households can add foods, recipes and tools of their own. In the admin, open **Curation**
(link in the top bar, admins only) to review them:

- **Foods:** *Promote* makes a household food a catalog food: pick a key, both names and the
  aisle. Stock, recipes, plan items and history keep pointing at it, so nothing moves. *Merge into…*
  moves one household food (and, if you tick them, the same-name foods of other households) into an
  existing catalog food. If the unit changes, enter the conversion ("1 old unit = N new units");
  a level food cannot become an amount food or the other way round.
- **Recipes:** a household recipe can be promoted only when its foods, its output food and its
  tools are all in the catalog; the page lists what to add first.
- **Tools:** promote a custom tool name to a catalog tool; every household that used the name is
  re-linked.

Every step shows a preview (how many stock lines, recipe lines, history entries and plan items in
how many households) and changes nothing until you confirm. A conversion cannot be undone;
the **History** tab says what was done, and a backup is the way back. Afterwards **export the
catalog files** (Foods, Tools, Recipes) and commit them to the catalog repository so it keeps in
step with the database.

## Backups

A nightly backup runs inside the `backup` service at `KH_BACKUP_HOUR` (default 03:00, in `KH_TIME_ZONE`).
It uses SQLite's own backup method, checks the result, and keeps the newest `KH_BACKUP_KEEP` (default 14).
Backups are owner-only files in the `kh-backups` Docker volume.

```bash
docker compose exec web python manage.py backup_db      # take a backup now
docker compose run --rm --entrypoint ls backup /backups  # list backups
```

**A backup on the same machine does not protect you from losing the machine.** Copy backups
somewhere else. Two simple ways:

```bash
# copy the newest backup to your computer
docker compose cp backup:/backups/. ./backups-copy

# or push it to another machine (encrypt first: backups hold personal data)
age -r <recipient-public-key> -o backup.age ./backups-copy/kitchenhelper-<date>.sqlite3
rsync backup.age friend@their-machine:kitchenhelper-backups/
```

**Is the backup running?** `docker compose ps` shows the `backup` service as `unhealthy` when the
newest backup is older than `KH_BACKUP_MAX_AGE_HOURS` (default 36). It starts as "starting" for
the first 26 hours, because no backup exists until the first night. To see why:
`docker compose exec backup python manage.py check_backup`.

Doing this once a week by hand is far better than never. The catalog itself can also be exported
by an admin (**Ingredients, select all, Export selected as CSV**) and kept in a Git repository.

### Restoring

Stop the app, restore, start it again. The current database is kept as `db.sqlite3.before-restore`.

```bash
docker compose stop web backup
docker compose run --rm --no-deps --entrypoint "python manage.py restore_db --file /backups/kitchenhelper-<date>.sqlite3 --yes" web
docker compose up -d
```

### Restoring onto another machine

1. Install KitchenHelper on the new machine as in [deployment.md](deployment.md), but do not start it yet.
2. Copy your backup file into its `kh-backups` volume (for example with `docker compose cp`).
3. Run the restore command above, then `docker compose up -d`.
4. Sign in and check the households and the catalog.

Try this once now, before you need it.

## Using the app without signal

Open the app once with a connection. The phone saves the pages of your household (Stock, Recipes,
Plan, Groceries, Tools, More, the "Use / Move / Discard / Cooked" pages and recipe details) and
quietly refreshes them in the background whenever you are online. Without signal every tab opens,
a banner says when the copy was saved, and you can tick items on the grocery list (ticks stay on
the phone). The installed app opens on your list of households.

**Quick actions work offline too**: use, move or throw away stock; mark a plan item done, eaten,
cooked or removed; mark a tool owned or missing; save your shopping. Without signal the change is
kept on the phone, the item shows "Waiting to be sent", and a link at the top of the page counts
what is waiting (it opens the **Changes to send** page). When the signal is back the changes are
sent one by one, in order, and each is applied once even if the connection drops while sending.
If one can no longer be applied (the item was removed, the list changed, there is not enough
stock any more) it stays on the **Changes to send** page with the reason until you dismiss it.

**Matching your own foods with the catalog.** A food you added yourself (offline or not) may exist
in the shared catalog. On **Stock**, a line "N foods you added may be in the catalog. Review" opens
**Did you mean …?**. For each food it proposes up to three catalog foods (accents and language
ignored). "Yes" moves your stock, history and recipe lines to the catalog food and keeps their
amounts; when the unit differs you enter the conversion ("1 item is how many g?"). "Accept all
exact matches" does it for every food with the same name and unit. "No, keep mine" is
remembered. Nothing is merged without your answer, and each merge is recorded in the catalog
change log (admin). This page needs a connection. Admins still curate what no household matched.

**Recipes work offline too.** Write, change, copy or delete a recipe, or add a food of your own;
a recipe can use a food you added offline and be planned, all in one go. They show as "Not sent
yet" and are sent in the order you made them.

**Planning and editing stock work offline too.** Add a recipe to the plan, change or remove a
plan item, or edit a stock line; each is kept and sent when the signal is back.

**Adding stock works offline.** On **Stock > Add**, the phone searches a small saved list of foods
(what you have used, your own foods and about a hundred common ones) as you type. A food that is
not on the list can be added as your own food (the page says the catalog cannot be searched). It
shows on the Stock page as "Not sent yet" until it is sent. Admins choose the common foods with the
**essential** box on a catalog food (or the `essential` column of the catalog file).

Good to know: a change is dated when you made it (up to 14 days back), not when it is sent. Anything about accounts, households or the catalog still needs a connection. Signing out with changes waiting asks
first, because they would be lost; signing out removes all saved pages and ticks from the phone.
To stop the background saving (for example to save mobile data on a shared server), set
`KH_OFFLINE_PREFETCH=false` in `.env`; pages you open are still saved.

## People and access

- **Block a user:** `/admin/`, **Users**, tick them, **Block selected users**. They keep their
  household memberships but cannot sign in.
- **Make someone an admin:** same page, **Promote selected users to admin**. Admins can see and do
  everything, including inside every household.
- **A user is locked out:** **Show a password reset link** gives you a one-time link to send them.
- **Delete an empty household:** `/admin/`, **Households**, filter **No members**.
- **Moderators** (inside a household) invite people, remove members and appoint other moderators.
  A household always keeps at least one moderator; an admin can assign one from the admin site.

## Good to know

- Sign-in and password reset are rate limited. The counters are per web worker, so the effective
  limit is a little looser than the numbers in the settings.
- The web address, the first admin and the catalog source are read from `.env` at start-up.
- Admin actions are not logged yet.

## Things worth knowing

- **Logs hide secret links.** The web log replaces the token in `/join/<token>` and password-reset addresses with `<hidden>`.
- **Restoring a backup rolls back accounts too.** Users blocked after the backup become active again and passwords return to their older values. Tell friends who changed their password since.
- **Accounts cannot be deleted in the admin site.** Block them instead, which keeps household history intact. The last active admin cannot be blocked or demoted.
- **Behind a proxy**, keep `KH_BIND=127.0.0.1` so only the proxy can reach the app; client addresses (used for rate limits) are read from `X-Forwarded-For`, which is only trustworthy when nothing else can connect directly.
