"""Forms for the catalog admin pages."""

from typing import Any

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from catalog.csv_io import MAX_CSV_BYTES


class CatalogImportForm(forms.Form):
    """Upload a CSV file. The button pressed decides: "Check the file" or "Import now"."""

    file = forms.FileField(label=_("CSV file"))
    update_existing = forms.BooleanField(
        required=False,
        label=_("Update entries that already exist"),
        help_text=_("Leave this off to add new entries only."),
    )

    def clean_file(self) -> "UploadedFile[Any]":
        upload: UploadedFile[Any] = self.cleaned_data["file"]
        if upload.size is not None and upload.size > MAX_CSV_BYTES:
            raise forms.ValidationError(_("The file is too large (the limit is 2 MB)."))
        return upload
