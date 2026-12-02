# Starter catalog (draft)

A first food and recipe catalog for trying out KitchenHelper. It is meant to be copied into the private catalog repository the app seeds from, then improved by an admin.

## Columns of `foods.csv`

| Column | Meaning |
|--------|---------|
| `key` | Stable identifier. Seeding adds rows whose key is new and never overwrites an existing entry, so keys must not change once published. |
| `name_en`, `name_fr` | English and French names. Both are required. |
| `measure_type` | `weight`, `volume`, `count` (whole items), `portions` (cooked dishes) or `level` (a bit left, a lot left, etc.). |
| `unit` | The single unit used for this food everywhere: `g`, `ml`, `item`, `portion` or `level`. |
| `default_location` | One of the fixed locations: `fridge`, `freezer`, `cellar`, `pantry`. |
| `default_shelf_life_days` | Days from purchase, as a starting suggestion. Empty means no expiry is suggested. |
| `default_pack_size` | Typical purchase quantity in the ingredient's unit, as a suggestion. Empty for `level` ingredients (a new purchase counts as full) and for always-available ingredients. |
| `always_available` | `true` for things always at hand, such as water: they appear in recipes but never go on grocery lists, never count as missing and are never subtracted from stock. `false` otherwise. |
| `aisle` | Required. Where to find it in a shop, used to group the grocery list: `produce`, `bakery`, `meat_fish`, `dairy_eggs`, `pantry`, `drinks`, `frozen` or `other`. |

## Recipe files

Seed `foods.csv` first. The recipe files refer to foods by their `key`. As with foods, a recipe is added only if its key is new and is never overwritten.

| File | Columns |
|------|---------|
| `recipes.csv` | `key`, `name_en`, `name_fr`, `servings`, `prep_minutes`, `cook_minutes`, `keeps_days`, `output_food_key`, `output_amount` |
| `recipe_ingredients.csv` | `recipe_key`, `food_key`, `quantity`, `measure_quantity`, `measure_en`, `measure_fr`, `note_en`, `note_fr` |
| `recipe_steps.csv` | `recipe_key`, `step`, `text_en`, `text_fr` |

Every recipe makes a food: `output_food_key` is a key of `foods.csv` and `output_amount` is how much of it the recipe makes for its stated `servings`, in that food's unit (4 for 4 portions of a dish, 600 for 600 g of cooked rice). A dish has its own food counted in `portions` (the dish food uses the recipe's key); a cooked staple like `cooked_rice` is the output of its own recipe, so other recipes can use it as a food. The output food cannot be measured by level or always available.

Rules for `recipe_ingredients.csv`:

- `quantity` is in the ingredient's own unit, for the recipe's stated `servings`. Count ingredients may be fractions (0.25 of a garlic head is about 2 cloves).
- `quantity` is blank for `level` ingredients (salt, oil, spices). Cooking then suggests no level change, and the user adjusts the level by hand.
- Notes are optional free text in both languages.
- `measure_quantity`, `measure_en` and `measure_fr` are an optional display measure shown next to the quantity, for example 3 yogurt pot(s) next to 225 g of flour. Stock calculations use only `quantity`. The display measure scales with the portions. A `level` ingredient can have a display measure without a quantity (the yogurt cake's oil is half a pot).
- A catalog recipe may only use foods from `foods.csv`. A recipe that refers to an unknown key is rejected and reported when seeding.

## Tool files

| File | Columns |
|------|---------|
| `tools.csv` | `key`, `name_en`, `name_fr` |
| `recipe_tools.csv` | `recipe_key`, `tool_key`, `required` |

Tools are deliberately generic (a pan, a pot, a blender) so a household's list stays short and recipes have no alternative groups. `required` is `true` when the recipe can't reasonably be made without the tool and `false` when the tool only helps. Seed `tools.csv` before `recipe_tools.csv`. A catalog recipe may only use catalog tools. Each household keeps its own list of the tools it owns; these files define only the catalog.

## Prepared dishes

`keeps_days` in `recipes.csv` is how many days the prepared dish keeps in the fridge. It is used to suggest an expiry date for the prepared meals that cooking produces. It is a rough, cautious default, not a food safety guarantee.

## Format

Comma separated, UTF-8 without a byte order mark. Spreadsheet programs in French locales may expect semicolons or a byte order mark when opening the file directly, so edit it in a text editor or through the app's export.

## Caution

Shelf lives, pack sizes and recipe quantities are rough starting values from general knowledge. They are not an authoritative food safety source. Check them, adjust them, and treat the use-by date printed on packaging as the real limit.
