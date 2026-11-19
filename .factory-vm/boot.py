"""Construit le cloud-config de la première création, sans secret GitHub/Anthropic."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def service(body):
    return (
        "[Unit]\nAfter=network.target factory-init.service\nRequires=factory-init.service\n[Service]\n"
        + body
        + "\n[Install]\nWantedBy=multi-user.target\n"
    )


def config(host_private, host_public, control_public):
    files = {}
    files["/opt/factory-vm/activity.py"] = (HERE / "activity.py").read_text()
    files["/etc/systemd/system/factory-init.service"] = """[Unit]
Description=État volatil de la factory
Before=factory-idle.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/install -d -m 0755 -o root -g root /run/factory-vm
ExecStart=/usr/bin/touch /run/factory-vm/lock
ExecStart=/usr/bin/install -m 0660 -o root -g factory /dev/null /run/factory-vm/last
ExecStart=/usr/bin/install -d -m 0750 -o factory -g factory /var/lib/factory-vm/requests
ExecStart=/usr/bin/touch /var/lib/factory-vm/checkout.lock
ExecStart=/usr/sbin/iptables -I OUTPUT -d 169.254.169.254 -m owner ! --uid-owner 0 -j REJECT
[Install]
WantedBy=multi-user.target
"""
    files["/etc/systemd/system/factory-idle.service"] = service(
        "ExecStart=/usr/bin/python3 /opt/factory-vm/activity.py watch\nRestart=on-failure"
    )
    files["/etc/systemd/system/factory-login.socket"] = """[Unit]
Description=SSH opérateur par connexion
[Socket]
ListenStream=2222
Accept=yes
[Install]
WantedBy=sockets.target
"""
    files["/etc/systemd/system/factory-login@.service"] = """[Unit]
After=factory-init.service
Requires=factory-init.service
[Service]
StandardInput=socket
StandardOutput=socket
StandardError=journal
ExecStart=/usr/bin/python3 /opt/factory-vm/activity.py login
"""
    files["/etc/ssh/factory_login"] = """HostKey /etc/ssh/ssh_host_ed25519_key
AllowUsers operator
LogLevel VERBOSE
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM yes
DisableForwarding no
Subsystem sftp internal-sftp
LoginGraceTime 30
"""
    files["/etc/ssh/sshd_config.d/00-factory.conf"] = (
        "AllowUsers root\nPermitRootLogin prohibit-password\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n"
    )
    return "#cloud-config\n" + json.dumps(
        {
            "disable_root": False,
            "ssh_pwauth": False,
            "ssh_deletekeys": True,
            "ssh_keys": {
                "ed25519_private": host_private,
                "ed25519_public": host_public,
            },
            "users": [
                {"name": "root", "ssh_authorized_keys": [control_public]},
                {"name": "factory", "shell": "/bin/bash", "lock_passwd": True},
                {
                    "name": "operator",
                    "shell": "/bin/bash",
                    "lock_passwd": True,
                    "sudo": "ALL=(ALL) NOPASSWD:ALL",
                },
            ],
            "write_files": [
                {"path": p, "permissions": "0644", "content": s}
                for p, s in files.items()
            ],
            "runcmd": [
                "systemctl daemon-reload",
                "systemctl enable --now factory-init.service factory-idle.service factory-login.socket",
                "systemctl reload ssh",
            ],
        }
    )
