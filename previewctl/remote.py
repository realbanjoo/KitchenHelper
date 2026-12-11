"""Run commands on the preview server and copy the project to it, over SSH."""

import shlex
import subprocess  # nosec B404
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

DEPLOY_ROOT = "/opt/kh"  # one folder per preview: <root>/<name>/src, port, touched, summary.txt
COMMAND_TIMEOUT_SECONDS = 1500  # a first Docker build on a small server can take minutes
SYNC_EXCLUDES = (
    "/.env",
    ".git",
    ".venv",
    "/data",
    ".claude",
    ".factory",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
)

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


def deployment_dir(name: str) -> str:
    return f"{DEPLOY_ROOT}/{name}"


def source_dir(name: str) -> str:
    return f"{deployment_dir(name)}/src"


class RemoteError(Exception):
    """A command on the server failed."""


class Remote:
    def __init__(
        self, host: str, key_file: Path, known_hosts: Path, run: Runner = subprocess.run
    ) -> None:
        self.host = host
        self._run = run
        self._ssh = [
            "ssh",
            "-i",
            str(key_file),
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            f"UserKnownHostsFile={known_hosts}",
            "-o",
            "ConnectTimeout=10",
        ]

    def run(self, command: str) -> str:
        return self._execute([*self._ssh, f"root@{self.host}", command])

    def write_file(self, path: str, content: str) -> None:
        """Write a file readable by root only. The content travels over stdin, not the command."""
        directory = path.rsplit("/", 1)[0]
        command = f"umask 077 && mkdir -p {shlex.quote(directory)} && cat > {shlex.quote(path)}"
        self._execute([*self._ssh, f"root@{self.host}", command], stdin=content)

    def wait_until_ready(
        self,
        sleep: Callable[[float], Any] = time.sleep,
        attempts: int = 60,
        delay: float = 10,
    ) -> None:
        """Wait for SSH, the first-boot setup and Docker to be ready."""
        probe = "cloud-init status --wait >/dev/null 2>&1; docker info >/dev/null 2>&1"
        for attempt in range(attempts):
            try:
                self.run(probe)
                return
            except RemoteError:
                if attempt < attempts - 1:
                    sleep(delay)
        raise RemoteError(f"The server {self.host} did not become ready in time.")

    def sync(self, source: Path | str, destination: str) -> None:
        """Copy the project to ``destination`` on the server, leaving its own settings alone."""
        command = [
            "rsync",
            "-az",
            "--delete",
            *(f"--exclude={pattern}" for pattern in SYNC_EXCLUDES),
            "--rsync-path",
            f"mkdir -p {destination} && rsync",
            "-e",
            shlex.join(self._ssh),
            str(source).rstrip("/") + "/",
            f"root@{self.host}:{destination}/",
        ]
        self._execute(command)

    def _execute(self, command: list[str], stdin: str | None = None) -> str:
        result = self._run(
            command,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
            input=stdin,
        )
        if result.returncode != 0:
            tail = (result.stderr or result.stdout).strip()[-500:]
            raise RemoteError(f"{command[0]} failed ({result.returncode}): {tail}")
        return result.stdout
