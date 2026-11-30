"""Forms for the catalog admin pages."""

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from catalog.csv_io import MAX_CSV_BYTES


class CatalogImportForm(forms.Form):
    """Upload a CSV file; by default only check it."""

    file = forms.FileField(label=_("CSV file"))
    update_existing = forms.BooleanField(
        required=False,
        label=_("Update entries that already exist"),
        help_text=_("Leave this off to add new entries only."),
    )
    dry_run = forms.BooleanField(
        required=False,
        initial=True,
        label=_("Only check the file, change nothing"),
    )

    def clean_file(self) -> UploadedFile:
        upload: UploadedFile = self.cleaned_data["file"]
        if upload.size is not None and upload.size > MAX_CSV_BYTES:
            raise forms.ValidationError(_("The file is too large (the limit is 2 MB)."))
        return upload
