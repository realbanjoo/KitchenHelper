"""Tests for running commands on the preview server over SSH."""

import subprocess
from pathlib import Path
from typing import Any

import pytest

from previewctl.remote import Remote, RemoteError

pytestmark = pytest.mark.unit


class FakeRun:
    def __init__(self, *results: tuple[int, str, str]) -> None:
        self.results = list(results)
        self.calls: list[list[str]] = []
        self.kwargs: list[dict[str, Any]] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        self.kwargs.append(kwargs)
        code, out, err = self.results.pop(0) if self.results else (0, "", "")
        return subprocess.CompletedProcess(command, code, out, err)


def remote(run: FakeRun, tmp_path: Path) -> Remote:
    return Remote("203.0.113.9", tmp_path / "key", tmp_path / "known", run=run)


def test_a_command_runs_over_ssh_without_prompts(tmp_path: Path) -> None:
    run = FakeRun((0, "hello\n", ""))
    assert remote(run, tmp_path).run("echo hello") == "hello\n"
    command = run.calls[0]
    assert command[0] == "ssh"
    assert "BatchMode=yes" in command
    assert "root@203.0.113.9" in command
    assert command[-1] == "echo hello"


def test_a_failing_command_raises_with_the_error_text(tmp_path: Path) -> None:
    run = FakeRun((1, "", "boom"))
    with pytest.raises(RemoteError, match="boom"):
        remote(run, tmp_path).run("false")


def test_waiting_retries_until_the_server_answers(tmp_path: Path) -> None:
    run = FakeRun((255, "", "refused"), (255, "", "refused"), (0, "", ""))
    sleeps: list[float] = []
    remote(run, tmp_path).wait_until_ready(sleep=sleeps.append, attempts=5, delay=7)
    assert sleeps == [7, 7]
    assert "cloud-init status --wait" in run.calls[-1][-1]


def test_waiting_gives_up_after_the_attempts(tmp_path: Path) -> None:
    run = FakeRun(*[(255, "", "refused")] * 3)
    with pytest.raises(RemoteError, match="did not become ready"):
        remote(run, tmp_path).wait_until_ready(sleep=lambda _: None, attempts=3, delay=1)


def test_sync_copies_the_project_but_keeps_the_servers_own_files(tmp_path: Path) -> None:
    run = FakeRun()
    remote(run, tmp_path).sync(tmp_path / "project", "/opt/kh/main/src")
    command = run.calls[0]
    assert command[0] == "rsync"
    assert "--delete" in command
    assert "--exclude=/.env" in command
    assert "--exclude=.git" in command
    assert command[-1] == "root@203.0.113.9:/opt/kh/main/src/"
    assert "mkdir -p /opt/kh/main/src" in " ".join(command)
    assert command[-2].endswith("project/")


def test_a_file_is_written_through_stdin_so_its_content_is_never_on_a_command_line(
    tmp_path: Path,
) -> None:
    run = FakeRun()
    remote(run, tmp_path).write_file("/opt/kh-preview/catalog.env", "TOKEN=s3cret\n")
    command = run.calls[0]
    assert "s3cret" not in " ".join(command)
    assert run.kwargs[0]["input"] == "TOKEN=s3cret\n"
    assert "umask 077" in command[-1]
    assert "/opt/kh-preview/catalog.env" in command[-1]
