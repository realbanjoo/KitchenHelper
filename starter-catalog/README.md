# Starter catalog (draft)

A first ingredient catalog for trying out KitchenHelper. It is meant to be copied into the private catalog repository the app seeds from, then improved by an admin.

## Columns of `ingredients.csv`

| Column | Meaning |
|--------|---------|
| `key` | Stable identifier. Seeding adds rows whose key is new and never overwrites an existing entry, so keys must not change once published. |
| `name_en`, `name_fr` | English and French names. Both are required. |
| `measure_type` | `weight`, `volume`, `count` (whole items) or `level` (a bit left, a lot left, etc.). |
| `unit` | The single unit used for this ingredient everywhere: `g`, `ml`, `item` or `level`. |
| `default_location` | One of the fixed locations: `fridge`, `freezer`, `cellar`, `pantry`. |
| `default_shelf_life_days` | Days from purchase, as a starting suggestion. Empty means no expiry is suggested. |
| `default_pack_size` | Typical purchase quantity in the ingredient's unit, as a suggestion. Empty for `level` ingredients (a new purchase counts as full). |

## Format

Comma separated, UTF-8 without a byte order mark. Spreadsheet programs in French locales may expect semicolons or a byte order mark when opening the file directly, so edit it in a text editor or through the app's export.

## Caution

Shelf lives and pack sizes are rough starting values from general knowledge. They are not an authoritative food safety source. Check them, adjust them, and treat the use-by date printed on packaging as the real limit.
