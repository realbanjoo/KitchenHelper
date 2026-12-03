"""What a recipe is made of when it comes in: limits and the plain inputs of the services."""

from dataclasses import dataclass
from decimal import Decimal

from catalog.models import Food, Tool

# Server-side limits (decision D12): the HTML limits can be bypassed.
MAX_RECIPES = 500
MAX_FOOD_LINES = 80
MAX_STEPS = 80
MAX_TOOL_LINES = 30
MAX_NAME_LENGTH = 120
MAX_STEP_TEXT = 1000
MAX_NOTE_LENGTH = 200
MAX_MEASURE_LENGTH = 60
MAX_MINUTES = 1440
MAX_KEEPS_DAYS = 365
MAX_AMOUNT = Decimal(10**7)
MAX_DECIMAL_PLACES = 3


@dataclass(frozen=True)
class IngredientInput:
    """One line as typed: the food's name, and an amount in its own unit."""

    food: str
    amount: Decimal | None
    measure_quantity: Decimal | None = None
    measure_name: str = ""
    note: str = ""


@dataclass(frozen=True)
class StepInput:
    text: str


@dataclass(frozen=True)
class ToolInput:
    tool: str
    required: bool = True


@dataclass(frozen=True)
class RecipeInput:
    """Everything the user entered for one custom recipe."""

    name: str
    servings: int
    prep_minutes: int | None
    cook_minutes: int | None
    keeps_days: int | None
    ingredients: tuple[IngredientInput, ...]
    steps: tuple[StepInput, ...]
    tools: tuple[ToolInput, ...]
    # What it makes. Empty: a household food named like the recipe, counted in portions, for the
    # servings. The amount is in the food's own unit, for the stated servings.
    output_food: str = ""
    output_amount: Decimal | None = None


@dataclass(frozen=True)
class ResolvedLine:
    food: Food
    amount: Decimal | None
    measure_quantity: Decimal | None
    measure_name: str
    note: str


@dataclass(frozen=True)
class ResolvedTool:
    """A tool line: a known tool, or the name of one the household does not have yet."""

    tool: Tool | None
    custom_name: str
    required: bool
