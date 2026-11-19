"""Une seule session Claude dans le checkout partagé. Un ticket survit au reboot."""

import fcntl
import subprocess as sp
import time
from pathlib import Path

from activity import QUEUE, activity

REPO = Path("/home/factory/project")
LOCK = Path("/var/lib/factory-vm/checkout.lock")


def runnable(rows):
    return any(
        row.split("\t", 1)[0] in {"new", "resume", "hold"} for row in rows.splitlines()
    )


def drain():
    with LOCK.open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tickets = list(QUEUE.iterdir())
        if not tickets:
            return
        with activity():
            rows = sp.check_output(["factory/bin/job", "queue"], cwd=REPO, text=True)
            if runnable(rows):
                sp.run(
                    [
                        "claude",
                        "-p",
                        "/factory run",
                        "--permission-mode",
                        "dontAsk",
                        "--allowedTools",
                        "Agent,Skill,Read,Grep,Glob,Bash,Edit,Write,SendMessage,TaskOutput",
                        "--disallowedTools",
                        "Bash(gh pr merge *),Bash(gh pr review *),Bash(gh pr merge),Bash(gh pr review)",
                    ],
                    cwd=REPO,
                    stdin=sp.DEVNULL,
                    stdout=sp.DEVNULL,
                    check=True,
                )
                return  # relecture de l'état durable, même si Claude sort prématurément
            for ticket in tickets:
                ticket.unlink(missing_ok=True)


if __name__ == "__main__":
    while True:
        if any(QUEUE.iterdir()):
            try:
                drain()
            except (sp.SubprocessError, OSError) as exc:
                print(f"Échec de la relève: {type(exc).__name__}", flush=True)
                time.sleep(50)
        time.sleep(5)
