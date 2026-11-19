"""Admission GitHub, allocation par nom unique et livraison SSH avec accusé de réception."""

import ipaddress
import json
import os
import shlex
import subprocess as sp
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from boot import config as cloud_config

HERE = Path(__file__).resolve().parent
E = os.environ


def admit(mode, repo):
    if mode == "start":
        return
    if mode == "issue":
        numbers = [int(E["ISSUE"])]
    else:
        # L'API Issues contient aussi les pull requests. Figer la liste avant de l'étiqueter.
        rows = sp.check_output(
            [
                "gh",
                "api",
                "--paginate",
                f"repos/{repo}/issues?state=open&per_page=100",
                "--jq",
                ".[] | select(.pull_request == null) | .number",
            ],
            text=True,
        )
        numbers = [int(n) for n in rows.split()]
    for n in numbers:
        sp.run(
            [
                "gh",
                "api",
                "--silent",
                "-X",
                "POST",
                f"repos/{repo}/issues/{n}/labels",
                "-f",
                "labels[]=factory",
            ],
            check=True,
        )


def api(path, data=None):
    req = urllib.request.Request(
        "https://api.hetzner.cloud/v1/" + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={
            "Authorization": "Bearer " + E["HCLOUD_TOKEN"],
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        code = json.load(exc).get("error", {}).get("code", "unknown")
        if exc.code in (409, 423, 429, 500, 502, 503, 504) or code in {
            "uniqueness_error",
            "locked",
            "conflict",
        }:
            return None
        raise RuntimeError(f"Hetzner HTTP {exc.code}: {code}") from None
    except (urllib.error.URLError, TimeoutError):
        return None


def ready(name, repo_id, cfg, cloud):
    found = api("servers?name=" + name)
    if found is None:
        return
    if not found["servers"]:
        api(
            "servers",
            {
                "name": name,
                "location": cfg["location"],
                "server_type": cfg["server_type"],
                "image": cfg["image"],
                "user_data": cloud,
                "labels": {"github-id": repo_id},
                "public_net": {"enable_ipv4": True, "enable_ipv6": True},
                "start_after_create": True,
            },
        )
        return
    (s,) = found["servers"]
    if s["labels"].get("github-id") != repo_id:
        raise RuntimeError("Collision de nom Hetzner : vérifier le serveur existant.")
    if s["status"] == "off":
        api(f"servers/{s['id']}/actions/poweron", {})
    if s["status"] == "running":
        return s


def key(tmp, name):
    path = tmp / name
    path.write_text(E[name].strip() + "\n")
    path.chmod(0o600)
    pub = sp.check_output(["ssh-keygen", "-y", "-P", "", "-f", path], text=True).strip()
    return path, " ".join(pub.split()[:2])


def main(mode, tmp):
    cfg = json.loads((HERE / "project.json").read_text())
    repo_id = str(int(E["REPO_ID"]))
    name = "gh-factory-" + repo_id
    control, _pub = key(tmp, "CONTROL_KEY")
    host, hostpub = key(tmp, "HOST_KEY")
    cloud = cloud_config(host.read_text(), hostpub, _pub)
    keys = cfg["ssh_public_keys"] or E.get("SSH_KEYS", "").strip().splitlines()
    if not keys or not all(
        E.get(k) for k in ("FACTORY_TOKEN", "ANTHROPIC_API_KEY", "HCLOUD_TOKEN")
    ):
        raise ValueError("Clés ou secrets absents")
    admit(mode, E["GITHUB_REPOSITORY"])
    payload = {
        "config": cfg,
        "repo": E["GITHUB_REPOSITORY"],
        "mode": mode,
        "base": E["BASE"],
        "head": E["GITHUB_SHA"],
        "token": E["FACTORY_TOKEN"],
        "anthropic": E["ANTHROPIC_API_KEY"],
        "system_files": json.loads(cloud.split("\n", 1)[1])["write_files"],
        "keys": keys,
        "worker": (HERE / "worker.py").read_text(),
        "unit": (HERE / "worker.service").read_text(),
        "ticket": str(int(E["GITHUB_RUN_ID"]))
        + "-"
        + str(int(E["GITHUB_RUN_ATTEMPT"])),
    }
    # Le protocole ne remet aucun secret avant vérification de la clé hôte.
    known = tmp / "known_hosts"
    code = (HERE / "receive.py").read_text()
    remote = (
        "cloud-init status --wait >/dev/null; test -e /run/factory-vm/lock || exit 75; exec python3 -c "
        + shlex.quote(code)
    )
    deadline = time.monotonic() + 9000
    while time.monotonic() < deadline:
        s = ready(name, repo_id, cfg, cloud)
        if s:
            ip = str(ipaddress.IPv4Address(s["public_net"]["ipv4"]["ip"]))
            known.write_text(f"{ip} {hostpub}\n")
            ret = sp.run(
                [
                    "ssh",
                    "-T",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "IdentitiesOnly=yes",
                    "-o",
                    "ConnectTimeout=8",
                    "-o",
                    "ServerAliveInterval=15",
                    "-o",
                    "ServerAliveCountMax=3",
                    "-o",
                    "StrictHostKeyChecking=yes",
                    "-o",
                    f"UserKnownHostsFile={known}",
                    "-i",
                    str(control),
                    "root@" + ip,
                    remote,
                ],
                input=json.dumps(payload),
                check=False,
                text=True,
            )
            if ret.returncode == 0:
                ssh = f"ssh -p 2222 -o StrictHostKeyChecking=yes -o 'KnownHostsCommand=/bin/echo %H {hostpub}' operator@{ip}"
                with open(E["GITHUB_STEP_SUMMARY"], "a") as f:
                    print(
                        f"Serveur **{name}** · ID Hetzner **{s['id']}**\n\n```sh\n{ssh}\n```",
                        file=f,
                    )
                return
            if ret.returncode not in (75, 255):
                raise RuntimeError(f"Préparation distante en échec ({ret.returncode})")
        time.sleep(6)
    raise TimeoutError(
        "VM inaccessible ; les labels admis sont conservés. Relancer le run."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        main(sys.argv[1], Path(d))
