"""Point de sérialisation local. L'horloge et le verrou vivent dans /run."""

import contextlib
import fcntl
import subprocess
import sys
import time
from pathlib import Path

RUN = Path("/run/factory-vm")
TICK = RUN / "last"
QUEUE = Path("/var/lib/factory-vm/requests")
LIMIT = 3600


def mark():
    with TICK.open("r+") as stamp:
        fcntl.flock(stamp, fcntl.LOCK_EX)
        stamp.seek(0)
        stamp.write(str(time.monotonic()))
        stamp.truncate()
        stamp.flush()


@contextlib.contextmanager
def activity():
    with (RUN / "lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        if (RUN / "closing").exists():
            raise SystemExit(75)
        mark()
        try:
            yield
        finally:
            mark()


def expired(now, last):
    return now - last > LIMIT


def tick(poweroff):
    with (RUN / "lock").open("r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            mark()
            return False
        if QUEUE.exists() and any(QUEUE.iterdir()):
            mark()
            return False
        if not TICK.stat().st_size:
            mark()
        if expired(time.monotonic(), float(TICK.read_text())):
            (RUN / "closing").touch()
            try:
                poweroff()
            except BaseException:
                (RUN / "closing").unlink(missing_ok=True)
                raise
            return True
    return False


if __name__ == "__main__":
    if sys.argv[1] == "watch":
        mark()
        while not tick(
            lambda: subprocess.run(["systemctl", "--no-block", "poweroff"], check=True)
        ):
            time.sleep(10)
    elif sys.argv[1] == "login":
        # sshd -e annonce une authentification réussie avant la boucle de session.
        # Une simple sonde TCP, ou un échec de login, ne renouvelle aucun bail.
        child = subprocess.Popen(
            ["/usr/sbin/sshd", "-i", "-e", "-f", "/etc/ssh/factory_login"],
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            for line in child.stderr:
                if line.startswith("Accepted publickey for operator "):
                    with activity():
                        for _ in child.stderr:
                            pass
                        sys.exit(child.wait())
            sys.exit(child.wait())
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait()
    else:
        with activity():
            sys.exit(subprocess.call(sys.argv[1:]))
