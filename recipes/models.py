"""Recipes: catalog recipes written by admins and custom recipes written by a household.

One model serves both. A catalog recipe has a unique ``key`` and both names; a custom recipe
belongs to a household, has no key, and keeps its single-language text in the ``_en`` fields
(display falls back to the other language when one is blank).
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from catalog.models import KEY_VALIDATOR, Ingredient, Tool
from core.i18n import pick_name
from households.models import Household
from inventory.models import CustomIngredient
from recipes.scaling import MAX_SERVINGS


class Recipe(models.Model):
    """A recipe: ingredient lines in each ingredient's own unit, steps and tools."""

    household = models.ForeignKey(
        Household, null=True, blank=True, on_delete=models.CASCADE, related_name="recipes"
    )
    key = models.CharField(
        _("key"),
        max_length=64,
        null=True,
        blank=True,
        unique=True,
        validators=[KEY_VALIDATOR],
        help_text=_("Stable identifier for catalog recipes. Never change it."),
    )
    name_en = models.CharField(_("English name"), max_length=120, blank=True)
    name_fr = models.CharField(_("French name"), max_length=120, blank=True)
    servings = models.PositiveSmallIntegerField(
        _("servings"),
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_SERVINGS)],
    )
    prep_minutes = models.PositiveSmallIntegerField(
        _("preparation (minutes)"), null=True, blank=True
    )
    cook_minutes = models.PositiveSmallIntegerField(_("cooking (minutes)"), null=True, blank=True)
    keeps_days = models.PositiveSmallIntegerField(
        _("keeps (days)"),
        null=True,
        blank=True,
        help_text=_("How many days the prepared dish keeps in the fridge."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["household", "name_en"], name="recipe_household_name_idx")]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(household__isnull=True, key__isnull=False)
                    & ~models.Q(key="")
                    & ~models.Q(name_en="")
                    & ~models.Q(name_fr="")
                )
                | (models.Q(household__isnull=False, key__isnull=True) & ~models.Q(name_en="")),
                name="recipe_catalog_or_custom_shape",
            ),
            models.CheckConstraint(
                condition=models.Q(servings__gte=1, servings__lte=MAX_SERVINGS),
                name="recipe_servings_in_range",
            ),
            models.UniqueConstraint(
                Lower("name_en"),
                "household",
                condition=models.Q(household__isnull=False),
                name="unique_custom_recipe_name",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def is_catalog(self) -> bool:
        return self.household_id is None

    def name_for(self, language: str | None) -> str:
        return pick_name(self.name_en, self.name_fr, language)

    @property
    def display_name(self) -> str:
        return self.name_for(translation.get_language())


class RecipeIngredient(models.Model):
    """One ingredient line. The amount is in the ingredient's own unit; level items have none."""

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="ingredients")
    position = models.PositiveSmallIntegerField()
    ingredient = models.ForeignKey(
        Ingredient, null=True, blank=True, on_delete=models.PROTECT, related_name="recipe_lines"
    )
    # RESTRICT: in use it cannot be deleted alone, but it goes with its household.
    custom_ingredient = models.ForeignKey(
        CustomIngredient,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="recipe_lines",
    )
    quantity = models.DecimalField(
        _("amount"), max_digits=10, decimal_places=3, null=True, blank=True
    )
    # An optional household measure shown next to the amount, such as 3 yogurt pots.
    measure_quantity = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    measure_en = models.CharField(max_length=60, blank=True)
    measure_fr = models.CharField(max_length=60, blank=True)
    note_en = models.CharField(max_length=200, blank=True)
    note_fr = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["recipe_id", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipe", "position"], name="unique_ingredient_position"
            ),
            models.CheckConstraint(
                condition=models.Q(ingredient__isnull=False, custom_ingredient__isnull=True)
                | models.Q(ingredient__isnull=True, custom_ingredient__isnull=False),
                name="recipe_line_one_ingredient",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__isnull=True) | models.Q(quantity__gte=0),
                name="recipe_line_amount_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(measure_quantity__isnull=True, measure_en="", measure_fr="")
                | (
                    models.Q(measure_quantity__isnull=False)
                    & (~models.Q(measure_en="") | ~models.Q(measure_fr=""))
                ),
                name="recipe_line_measure_complete",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.recipe_id}:{self.position}"


class RecipeStep(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveSmallIntegerField()
    text_en = models.TextField(blank=True)
    text_fr = models.TextField(blank=True)

    class Meta:
        ordering = ["recipe_id", "position"]
        constraints = [
            models.UniqueConstraint(fields=["recipe", "position"], name="unique_step_position"),
            models.CheckConstraint(
                condition=~models.Q(text_en="") | ~models.Q(text_fr=""),
                name="recipe_step_has_text",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.recipe_id}:{self.position}"


class RecipeTool(models.Model):
    """A tool a recipe needs: a catalog tool, or (custom recipes only) a custom tool name."""

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="tools")
    tool = models.ForeignKey(
        Tool, null=True, blank=True, on_delete=models.PROTECT, related_name="recipe_lines"
    )
    custom_name = models.CharField(max_length=120, blank=True)
    required = models.BooleanField(
        _("required"),
        default=True,
        help_text=_("Off when the tool only helps; a missing tool never blocks a recipe."),
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tool__isnull=False, custom_name="")
                | models.Q(tool__isnull=True, custom_name__gt=""),
                name="recipe_tool_catalog_or_custom",
            ),
            models.UniqueConstraint(fields=["recipe", "tool"], name="unique_recipe_catalog_tool"),
            models.UniqueConstraint(
                Lower("custom_name"),
                "recipe",
                condition=~models.Q(custom_name=""),
                name="unique_recipe_custom_tool",
            ),
        ]

    def __str__(self) -> str:
        return self.custom_name or (self.tool.display_name if self.tool is not None else "")
