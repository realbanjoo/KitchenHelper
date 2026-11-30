"""Where catalog files come from: a private GitHub repository or a local folder.

The GitHub token is only ever sent in a request header. It is never put in a URL, an error
message or a log line.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import requests
from django.conf import settings
from django.utils.translation import gettext as _

from catalog.csv_io import MAX_CSV_BYTES, CatalogFileError, decode_upload
from core.errors import DomainError

API_ROOT = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "KitchenHelper-catalog-seeder"
REQUEST_TIMEOUT_SECONDS = 10
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class CatalogFetchError(DomainError):
    """A catalog file could not be fetched. The message never contains the token."""


class CatalogSource(Protocol):
    """Anything that can return the text of a catalog file by name."""

    def fetch(self, filename: str) -> str: ...


@dataclass(frozen=True)
class DirectorySource:
    """Catalog files in a folder inside the container."""

    root: Path

    def fetch(self, filename: str) -> str:
        if Path(filename).name != filename or filename in ("", ".", ".."):
            raise CatalogFetchError(_("Invalid catalog file name."))
        path = self.root / filename
        if not path.is_file():
            raise CatalogFetchError(
                _("%(name)s was not found in the catalog folder.") % {"name": filename}
            )
        try:
            return decode_upload(path.read_bytes())
        except CatalogFileError as error:
            raise CatalogFetchError(str(error)) from error


@dataclass(frozen=True)
class GitHubSource:
    """Catalog files in a (private) GitHub repository, read with a read-only token."""

    repo: str
    path: str
    ref: str
    token: str

    def fetch(self, filename: str) -> str:
        location = "/".join(part for part in (self.path.strip("/"), filename) if part)
        url = f"{API_ROOT}/repos/{self.repo}/contents/{quote(location)}"
        headers = {
            "Accept": "application/vnd.github.raw+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": USER_AGENT,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        params = {"ref": self.ref} if self.ref else None
        try:
            response = requests.get(
                url, headers=headers, params=params, timeout=REQUEST_TIMEOUT_SECONDS, stream=True
            )
        except requests.RequestException:
            raise CatalogFetchError(_("Could not reach GitHub.")) from None
        with response:
            self._check_status(response.status_code, filename)
            return self._read_text(response)

    @staticmethod
    def _check_status(status: int, filename: str) -> None:
        if status in (401, 403):
            raise CatalogFetchError(
                _("GitHub refused the access token (expired, or no read access to the contents).")
            )
        if status == 404:
            raise CatalogFetchError(
                _("%(name)s was not found, or the token cannot see the repository.")
                % {"name": filename}
            )
        if status != 200:
            raise CatalogFetchError(
                _("GitHub answered with status %(status)d.") % {"status": status}
            )

    @staticmethod
    def _read_text(response: requests.Response) -> str:
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(chunk_size=65536):
            total += len(chunk)
            if total > MAX_CSV_BYTES:
                raise CatalogFetchError(_("The file is too large (the limit is 2 MB)."))
            chunks.append(chunk)
        try:
            return decode_upload(b"".join(chunks))
        except CatalogFileError as error:
            raise CatalogFetchError(str(error)) from error


def source_from_settings() -> CatalogSource | None:
    """Build the configured source: a local folder wins over GitHub; none means no seeding."""
    directory = str(settings.CATALOG_DIR).strip()
    if directory:
        return DirectorySource(Path(directory))
    repo = str(settings.CATALOG_GITHUB_REPO).strip()
    if not repo:
        return None
    if not REPO_PATTERN.match(repo) or {".", ".."} & set(repo.split("/")):
        raise CatalogFetchError(_("KH_CATALOG_GITHUB_REPO must look like owner/name."))
    return GitHubSource(
        repo=repo,
        path=str(settings.CATALOG_GITHUB_PATH).strip().strip("/"),
        ref=str(settings.CATALOG_GITHUB_REF).strip(),
        token=str(settings.CATALOG_GITHUB_TOKEN).strip(),
    )
