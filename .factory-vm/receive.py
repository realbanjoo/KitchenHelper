"""Programme envoyé via SSH authentifié. Les données arrivent uniquement sur stdin."""

import fcntl
import json
import os
import re
import subprocess as sp
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/opt/factory-vm")
from activity import QUEUE, activity

STATE = Path("/var/lib/factory-vm")
HOME_DIR = Path("/home/factory")
PROJECT = HOME_DIR / "project"


def write(path, data, mode=0o600, owner=None):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data.encode())
        os.fchmod(f.fileno(), mode)
        if owner:
            import pwd

            user = pwd.getpwnam(owner)
            os.fchown(f.fileno(), user.pw_uid, user.pw_gid)
    os.replace(f.name, path)


def setup(p):
    repo, base = p["repo"], p["base"]
    env = dict(
        os.environ,
        HOME=str(HOME_DIR),
        GH_TOKEN=p["token"],
        GH_PROMPT_DISABLED="1",
        GIT_TERMINAL_PROMPT="0",
        ANTHROPIC_API_KEY=p["anthropic"],
    )

    def user(*args, cwd=None):
        return sp.run(
            ["runuser", "-u", "factory", "--", *args],
            env=env,
            cwd=cwd or HOME_DIR,
            check=True,
            stdout=sp.PIPE,
            text=True,
        ).stdout.strip()

    # Actualiser aussi les éléments qui avaient été posés au premier démarrage.
    changed = []
    for file in p["system_files"]:
        path = Path(file["path"])
        if not path.exists() or path.read_text() != file["content"]:
            write(path, file["content"], int(file["permissions"], 8))
            changed.append(path.name)
    if changed:
        sp.run(["systemctl", "daemon-reload"], check=True)
        if {"activity.py", "factory-idle.service"} & set(changed):
            sp.run(["systemctl", "restart", "factory-idle.service"], check=True)
        if "factory-login.socket" in changed:
            sp.run(["systemctl", "restart", "factory-login.socket"], check=True)
        if "00-factory.conf" in changed:
            sp.run(["systemctl", "reload", "ssh"], check=True)
    cfg = p["config"]
    version = cfg["claude_version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or tuple(
        map(int, version.split("."))
    ) < (2, 1, 257):
        raise ValueError("Version Claude incompatible")
    if not p["keys"]:
        raise ValueError("Clé SSH opérateur requise")
    for k in p["keys"]:
        if "\n" in k or not re.match(
            r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-[\w-]+) [A-Za-z0-9+/=]+(?: |$)", k
        ):
            raise ValueError("Clé SSH publique invalide")
    sp.run(
        [
            "install",
            "-d",
            "-m",
            "0700",
            "-o",
            "operator",
            "-g",
            "operator",
            "/home/operator/.ssh",
        ],
        check=True,
    )
    write(
        "/home/operator/.ssh/authorized_keys",
        "\n".join(p["keys"]) + "\n",
        owner="operator",
    )
    # La version ne dépend ni du numéro de run ni des secrets en clair.
    import hashlib

    fingerprint = hashlib.sha256(
        json.dumps(
            [p["head"], version, p["token"], p["anthropic"], p["worker"], p["unit"]]
        ).encode()
    ).hexdigest()
    installed = STATE / "installed"
    if not installed.exists() or installed.read_text() != fingerprint:
        with (STATE / "checkout.lock").open("r") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not installed.exists() or installed.read_text() != fingerprint:
                if not (STATE / "packages").exists():
                    sp.run(["apt-get", "-qq", "update"], check=True)
                    sp.run(
                        [
                            "apt-get",
                            "install",
                            "-y",
                            "-qq",
                            "git",
                            "gh",
                            "nodejs",
                            "npm",
                            "ca-certificates",
                        ],
                        env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
                        check=True,
                    )
                    (STATE / "packages").touch()
                if (
                    not Path("/usr/local/bin/claude").exists()
                    or version
                    not in sp.check_output(["claude", "--version"], text=True).split()
                ):
                    sp.run(
                        [
                            "npm",
                            "install",
                            "--prefix",
                            "/usr/local",
                            "-g",
                            "@anthropic-ai/claude-code@" + version,
                        ],
                        check=True,
                    )
                user("gh", "api", "user", "--jq", ".login")
                user("gh", "auth", "setup-git")
                user("claude", "auth", "status", "--json")
                user("git", "config", "--global", "user.name", "Factory")
                user(
                    "git",
                    "config",
                    "--global",
                    "user.email",
                    "factory@users.noreply.github.com",
                )
                if not (PROJECT / ".git").exists():
                    user(
                        "git",
                        "clone",
                        "--branch",
                        base,
                        f"https://github.com/{repo}.git",
                        str(PROJECT),
                    )
                user("git", "fetch", "origin", base, cwd=PROJECT)
                user("git", "merge", "--ff-only", "origin/" + base, cwd=PROJECT)
                settings = json.loads((PROJECT / "factory/config.json").read_text())
                if (
                    settings["base_branch"] != base
                    or type(settings["concurrency"]) != int
                    or not 1 <= settings["concurrency"] <= 3
                ):
                    raise ValueError("Vérifier base_branch et concurrency (1–3)")
                if settings["labels"]["queue"] != "factory":
                    raise ValueError("Le label interne doit rester factory")
                for source in cfg["skills"]:
                    for path in source["paths"]:
                        if not (
                            PROJECT / ".claude/skills" / Path(path).name / "SKILL.md"
                        ).is_file():
                            raise ValueError("Skill absent, relancer le bootstrap")
                user("factory/bin/job", "queue", cwd=PROJECT)
                for val in [p["token"], p["anthropic"]]:
                    if not re.fullmatch(r"[A-Za-z0-9_.-]+", val):
                        raise ValueError("Format de jeton inattendu")
                write(
                    "/etc/factory-worker.env",
                    "GH_TOKEN="
                    + p["token"]
                    + "\nANTHROPIC_API_KEY="
                    + p["anthropic"]
                    + "\n",
                    0o600,
                )
                write("/opt/factory-vm/worker.py", p["worker"], 0o644)
                write("/etc/systemd/system/factory-worker.service", p["unit"], 0o644)
                sp.run(["systemctl", "daemon-reload"], check=True)
                # Un worker qui attend ici le verrou n'a aucune session Claude active.
                sp.run(["systemctl", "enable", "factory-worker.service"], check=True)
                sp.run(["systemctl", "restart", "factory-worker.service"], check=True)
                write(installed, fingerprint)
    paths = [
        ".claude/skills/factory/SKILL.md",
        "factory/bin/job",
        "factory/bin/gate",
        "factory/bin/route",
        "factory/checks.sh",
    ]
    paths.extend(
        ".claude/skills/" + Path(path).name + "/SKILL.md"
        for source in cfg["skills"]
        for path in source["paths"]
    )
    for path in paths:
        if not (PROJECT / path).is_file():
            raise RuntimeError("Installation incomplète : " + path)
    sp.run(["systemctl", "start", "factory-worker.service"], check=True)
    for unit in [
        "factory-login.socket",
        "factory-idle.service",
        "factory-worker.service",
    ]:
        sp.run(["systemctl", "is-active", "--quiet", unit], check=True)
    if p["mode"] != "start":
        try:
            fd = os.open(
                QUEUE / p["ticket"],
                os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY,
                0o600,
            )
        except FileExistsError:
            pass
        else:
            os.close(fd)


with activity(), (STATE / "prepare.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    setup(json.load(sys.stdin))
