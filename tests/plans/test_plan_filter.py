"""Filtering, counting, grouping and sorting of the plan table (pure, no browser)."""

from types import SimpleNamespace
from typing import Any

import pytest
from django.http import QueryDict

from plans.models import Kind
from plans.plan_filter import (
    PlanFilter,
    facet_counts,
    filter_items,
    group_items,
    panel_facets,
    status_bucket,
)

pytestmark = pytest.mark.unit


def item(
    title: str,
    *,
    kind: str = "cook",
    short: tuple[Any, ...] = (),
    tools: tuple[str, ...] = (),
    recipe: bool = True,
    pk: int = 1,
) -> Any:
    entry = SimpleNamespace(pk=pk, title=title, kind=kind, recipe_id=1 if recipe else None)
    return SimpleNamespace(
        entry=entry, short=short, missing_tools=tools, has_recipe=recipe, kind_label=kind
    )


def params(query: str = "") -> PlanFilter:
    return PlanFilter.from_params(QueryDict(query))


@pytest.mark.parametrize(
    ("view", "bucket"),
    [
        (item("a"), "ready"),
        (item("a", short=("flour",)), "short"),
        (item("a", tools=("Pan",)), "tool"),
        (item("a", short=("flour",), tools=("Pan",)), "short"),
        (item("a", recipe=False), "norecipe"),
    ],
)
def test_status_buckets(view: Any, bucket: str) -> None:
    assert status_bucket(view) == bucket


def test_parsing_ignores_unknown_values() -> None:
    f = params("kind=cook&kind=eat&status=short&status=nope&q=%20Pain%20")
    assert (f.kinds, f.statuses, f.text) == ({"cook"}, {"short"}, "Pain")
    assert params("group=bogus&sort=bogus&density=huge") == PlanFilter()
    assert params("group=status&sort=name&density=compact").density == "compact"
    assert params().is_active is False and params("q=a").is_active is True


@pytest.fixture
def items() -> list[Any]:
    return [
        item("Zucchini bake", pk=1),
        item("Bread", kind="prep", short=("flour",), pk=2),
        item("Pizza", tools=("Oven",), pk=3),
    ]


def test_filters_combine_and_text_ignores_accents_and_case(items: list[Any]) -> None:
    assert [i.entry.title for i in filter_items(items, params("kind=prep"))] == ["Bread"]
    assert [i.entry.title for i in filter_items(items, params("status=tool&status=short"))] == [
        "Bread",
        "Pizza",
    ]
    assert [i.entry.title for i in filter_items(items, params("q=ZUCCH"))] == ["Zucchini bake"]
    assert filter_items(items, params("kind=prep&status=ready")) == []


def test_each_facet_is_counted_without_its_own_filter(items: list[Any]) -> None:
    counts = facet_counts(items, params("kind=prep"))
    assert counts.kind == {"cook": 2, "prep": 1}
    assert counts.status["short"] == 1 and counts.status["ready"] == 0
    assert (counts.shown, counts.total) == (1, 3)


def test_groups_follow_the_choice_and_keep_the_order_added(items: list[Any]) -> None:
    by_kind = group_items(items, params())
    assert [(g.key, [i.entry.title for i in g.rows]) for g in by_kind.groups] == [
        ("cook", ["Zucchini bake", "Pizza"]),
        ("prep", ["Bread"]),
    ]
    flat = group_items(items, params("group=none&sort=name"))
    assert [i.entry.title for i in flat.groups[0].rows] == ["Bread", "Pizza", "Zucchini bake"]
    by_status = group_items(items, params("group=status"))
    assert [g.key for g in by_status.groups] == ["short", "tool", "ready"]
    assert group_items([], params()).groups == []


def test_panel_blocks_mark_the_chosen_options(items: list[Any]) -> None:
    f = params("kind=cook")
    blocks = panel_facets(f, facet_counts(items, f))
    assert [b.name for b in blocks] == ["kind", "status"]
    cook = next(o for o in blocks[0].options if o.value == Kind.COOK)
    assert cook.checked and cook.count == 2
