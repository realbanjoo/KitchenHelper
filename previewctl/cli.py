"""Command line used by the GitHub workflows: ``python -m previewctl up|watch|sweep``."""

import argparse
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from previewctl import service
from previewctl.catalog_report import summarize
from previewctl.hetzner import Hetzner, HetznerError, urllib_request
from previewctl.keys import derive_keypair
from previewctl.remote import Remote, RemoteError

KEY_FILE_NAME = "kh_preview_key"
KNOWN_HOSTS_NAME = "kh_preview_known_hosts"


def prepare_key(ssh_dir: Path) -> str:
    """Write the private key (owner-only) and return the public key."""
    private, public = derive_keypair(os.environ["HCLOUD_TOKEN"])
    ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(ssh_dir / KEY_FILE_NAME, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(private)
    return public


_SAFE_VALUE = re.compile(r"^[A-Za-z0-9_./:@+=-]+$")


def catalog_settings() -> str:
    """Settings that make the preview load the catalog from the private repository, or ""."""
    token = os.environ.get("KH_CATALOG_GITHUB_TOKEN", "").strip()
    if not token:
        return ""
    repo = os.environ.get("KH_CATALOG_GITHUB_REPO", "").strip()
    for name, value in (("KH_CATALOG_GITHUB_REPO", repo), ("KH_CATALOG_GITHUB_TOKEN", token)):
        if not _SAFE_VALUE.match(value):
            raise HetznerError(f"{name} is empty or contains characters that are not allowed.")
    return f"KH_CATALOG_GITHUB_REPO={repo}\nKH_CATALOG_GITHUB_TOKEN={token}\n"


_SAFE_PASSWORD = re.compile(r"^[A-Za-z0-9_./:@+=!%^*()~-]{12,}$")


def admin_settings() -> str:
    """Settings for a fixed preview admin password saved once as a GitHub secret, or ""."""
    password = os.environ.get("PREVIEW_ADMIN_PASSWORD", "").strip()
    if not password:
        return ""
    if not _SAFE_PASSWORD.match(password):
        raise HetznerError(
            "PREVIEW_ADMIN_PASSWORD must be at least 12 characters, using only letters, digits "
            "and _ . / : @ + = ! % ^ * ( ) ~ -"
        )
    # SYNC makes every deploy set the admin's password from the secret, even on a server whose
    # database already has the admin (otherwise a changed secret would never take effect).
    return (
        f"KH_ADMIN_PASSWORD={password}\n"
        "KH_ADMIN_MUST_CHANGE_PASSWORD=false\n"
        "KH_ADMIN_SYNC_PASSWORD=true\n"
    )


def _notice(result: service.PreviewResult) -> str:
    """A GitHub annotation: shown at the top of the run page, also in the mobile app."""
    text = f"Open {result.url}\n{result.credentials.strip()}".strip()
    return "::notice title=KitchenHelper preview::" + text.replace("\n", "%0A")


def _summary(result: service.PreviewResult) -> str:
    state = (
        "Reused the running preview server." if result.reused else "Started a new preview server."
    )
    return "\n".join(
        [
            "## KitchenHelper preview",
            "",
            f"**Open:** {result.url}",
            "",
            state,
            "",
            "```",
            result.credentials.strip() or "Sign in with the admin you chose earlier.",
            "```",
            "",
            "Catalog loading:",
            "",
            "```",
            result.catalog or "no catalog messages found",
            "```",
            "",
            "The password only works until you first sign in (you then choose your own).",
            "The server is deleted automatically after an hour with no visits.",
            "",
        ]
    )


def _up(
    args: argparse.Namespace,
    client: Hetzner,
    make_remote: Callable[[str], Remote],
    public_key: str,
) -> None:
    """Deploy this preview, then report the address, the catalog verdict and the summary."""
    result = service.up(
        client,
        make_remote=make_remote,
        source=args.source,
        public_key=public_key,
        now=time.time(),
        name=args.name,
        server_env=catalog_settings() + admin_settings(),
    )
    if os.environ.get("GITHUB_ACTIONS"):
        print(_notice(result))
    print(f"Preview is ready at {result.url}")
    wants_github = bool(os.environ.get("KH_CATALOG_GITHUB_TOKEN", "").strip())
    verdict = summarize(result.catalog, expect_github=wants_github)
    print(f"Catalog: {verdict.text}")
    if not verdict.ok:
        print(f"::warning title=Catalog::{verdict.text}")
    if os.environ.get("GITHUB_OUTPUT"):
        # Only the address and a one-word catalog verdict: they become the title of the next job,
        # which anyone can see. Never a password.
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write(f"url={result.url}\ncatalog={'OK' if verdict.ok else 'CHECK LOG'}\n")
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write(_summary(result))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="previewctl")
    parser.add_argument("command", choices=["up", "watch", "sweep", "destroy"])
    parser.add_argument(
        "--name",
        default=os.environ.get("PREVIEW_NAME", "preview"),
        help='name of this preview (default: PREVIEW_NAME, else "preview")',
    )
    parser.add_argument("--source", default=".", help="project folder to copy to the server")
    parser.add_argument("--summary", default="", help="file to write the result summary to")
    args = parser.parse_args(argv)

    if not os.environ.get("HCLOUD_TOKEN"):
        print("error: the HCLOUD_TOKEN secret is not set (see docs/preview.md).", file=sys.stderr)
        return 2

    ssh_dir = Path(os.environ.get("KH_PREVIEW_SSH_DIR") or Path.home() / ".ssh")
    public_key = prepare_key(ssh_dir)
    client = Hetzner(urllib_request(os.environ["HCLOUD_TOKEN"]))

    def make_remote(ip: str) -> Remote:
        return Remote(ip, ssh_dir / KEY_FILE_NAME, ssh_dir / KNOWN_HOSTS_NAME)

    try:
        if args.command == "up":
            _up(args, client, make_remote, public_key)
        elif args.command == "destroy":
            removed = service.destroy_all(client)
            print(f"Removed {removed} preview server(s)." if removed else "Nothing to remove.")
        elif args.command == "watch":
            print(f"Watch ended: {service.watch(client, make_remote=make_remote)}")
        else:
            outcome = service.check_idle(client, make_remote=make_remote, now=time.time())
            print(f"Sweep result: {outcome}")
    except (HetznerError, RemoteError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
