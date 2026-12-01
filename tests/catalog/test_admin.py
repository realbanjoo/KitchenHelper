"""Tests for the catalog tools in the Django admin site."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from catalog.csv_io import INGREDIENT_COLUMNS
from catalog.models import Ingredient, Tool

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog"
HEADER = ",".join(INGREDIENT_COLUMNS[:-1])  # files without the optional aisle column
FLOUR = "flour,Wheat flour,Farine de blé,weight,g,pantry,365,1000,false"
RICE = "rice,Rice,Riz,weight,g,pantry,730,1000,false"
BAD = "oats,Oats,Avoine,weight,g,attic,365,500,false"


@pytest.fixture
def admin_client(client: Client, make_admin: Callable[..., Any]) -> Client:
    client.force_login(make_admin(email="root@example.org"))
    return client


def csv_file(*lines: str, header: str = HEADER) -> SimpleUploadedFile:
    body = "\n".join([header, *lines]) + "\n"
    return SimpleUploadedFile("ingredients.csv", body.encode(), content_type="text/csv")


def import_url(kind: str = "ingredient") -> str:
    return reverse(f"admin:catalog_{kind}_import_csv")


def upload(client: Client, file: SimpleUploadedFile, *, check: bool = False, **flags: str) -> Any:
    """Post the import form. By default press "Import now"; ``check=True`` presses "Check"."""
    data: dict[str, Any] = {"file": file, **flags}
    data["check" if check else "import"] = "1"
    return client.post(import_url(), data)


def make_flour(**overrides: Any) -> Ingredient:
    fields: dict[str, Any] = {
        "key": "flour",
        "name_en": "Wheat flour",
        "name_fr": "Farine",
        "measure_type": "weight",
        "unit": "g",
        "default_location": "pantry",
        "default_shelf_life_days": 365,
        "default_pack_size": Decimal("1000"),
    }
    fields.update(overrides)
    return Ingredient.objects.create(**fields)


# --- Export --------------------------------------------------------------------------------------


def test_the_export_action_downloads_the_selected_ingredients_as_csv(admin_client: Client) -> None:
    flour = make_flour()
    response = admin_client.post(
        reverse("admin:catalog_ingredient_changelist"),
        {"action": "export_selected_csv", "_selected_action": [str(flour.pk)]},
    )
    assert response["Content-Type"].startswith("text/csv")
    assert "attachment" in response["Content-Disposition"]
    lines = response.content.decode().splitlines()
    assert lines[0] == ",".join(INGREDIENT_COLUMNS)  # the export includes the aisle
    assert lines[1].startswith("flour,Wheat flour")


def test_the_export_escapes_names_a_spreadsheet_would_run(admin_client: Client) -> None:
    tool = Tool.objects.create(key="evil", name_en="=HYPERLINK(1)", name_fr="Outil")
    response = admin_client.post(
        reverse("admin:catalog_tool_changelist"),
        {"action": "export_selected_csv", "_selected_action": [str(tool.pk)]},
    )
    assert "'=HYPERLINK(1)" in response.content.decode()


# --- Import --------------------------------------------------------------------------------------


def test_only_admins_can_open_the_import_page(
    client: Client, make_user: Callable[..., Any]
) -> None:
    assert client.get(import_url()).status_code == 302  # sent to the admin sign-in
    client.force_login(make_user(is_staff=True))
    assert client.get(import_url()).status_code == 403


def test_the_import_page_shows_the_upload_form(admin_client: Client) -> None:
    page = admin_client.get(import_url()).content.decode()
    assert 'type="file"' in page


def test_a_check_only_run_previews_the_file_and_changes_nothing(admin_client: Client) -> None:
    response = upload(admin_client, csv_file(FLOUR, RICE), check=True)
    assert response.status_code == 200
    assert "2 new" in response.content.decode()
    assert Ingredient.objects.count() == 0


def test_an_import_creates_the_new_rows(admin_client: Client) -> None:
    upload(admin_client, csv_file(FLOUR, RICE))
    assert Ingredient.objects.count() == 2


def test_a_file_with_errors_changes_nothing_not_even_its_good_rows(admin_client: Client) -> None:
    response = upload(admin_client, csv_file(FLOUR, BAD))
    page = response.content.decode()
    assert "default_location" in page
    assert Ingredient.objects.count() == 0


def test_a_file_with_missing_columns_is_refused_with_a_message(admin_client: Client) -> None:
    response = upload(admin_client, csv_file("flour,Flour", header="key,name_en"))
    assert "name_fr" in response.content.decode()
    assert Ingredient.objects.count() == 0


def test_existing_rows_are_kept_unless_the_update_box_is_ticked(admin_client: Client) -> None:
    make_flour()
    edited = "flour,Wheat flour,Farine,weight,g,pantry,7,1000,false"
    upload(admin_client, csv_file(edited))
    assert Ingredient.objects.get(key="flour").default_shelf_life_days == 365
    upload(admin_client, csv_file(edited), update_existing="on")
    assert Ingredient.objects.get(key="flour").default_shelf_life_days == 7


def test_tools_can_be_imported_too(admin_client: Client) -> None:
    file = SimpleUploadedFile("tools.csv", b"key,name_en,name_fr\npan,Pan,Poele\n")
    admin_client.post(import_url("tool"), {"file": file, "import": "1"})
    assert Tool.objects.filter(key="pan").exists()


# --- Fetch from the catalog source ---------------------------------------------------------------


def test_the_fetch_button_seeds_from_the_configured_source(
    admin_client: Client, settings: Any
) -> None:
    settings.CATALOG_DIR = str(STARTER)
    response = admin_client.post(reverse("admin:catalog_ingredient_fetch_github"), follow=True)
    assert response.status_code == 200
    assert Ingredient.objects.count() >= 100
    assert "ingredients:" in response.content.decode().lower()  # the admin capitalises messages


def test_the_fetch_button_says_so_when_no_source_is_configured(
    admin_client: Client, settings: Any
) -> None:
    settings.CATALOG_DIR = ""
    settings.CATALOG_GITHUB_REPO = ""
    response = admin_client.post(reverse("admin:catalog_tool_fetch_github"), follow=True)
    assert "no catalog source configured" in response.content.decode()


def test_the_fetch_button_needs_post_and_an_admin(
    client: Client, make_user: Callable[..., Any]
) -> None:
    client.force_login(make_user(is_staff=True))
    assert client.post(reverse("admin:catalog_ingredient_fetch_github")).status_code == 403


def test_the_import_page_has_the_safe_check_button_first_so_enter_never_imports(
    admin_client: Client,
) -> None:
    page = admin_client.get(import_url()).content.decode()
    assert page.index('value="Check the file"') < page.index('value="Import now"')
    assert "Check or import" not in page and "dry_run" not in page


def test_enter_in_the_form_without_pressing_import_only_checks(admin_client: Client) -> None:
    response = admin_client.post(import_url(), {"file": csv_file(FLOUR, RICE)})
    assert response.status_code == 200 and Ingredient.objects.count() == 0
