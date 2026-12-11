"""Turn the preview server's catalog log lines into a short, honest verdict.

Run on the preview server by the ``report`` hook in preview.toml (standard library only):
``catalog_report.py --expect-github|--no-github < log``. Exit status 0 means the catalog loaded.
"""

import re
import sys
from dataclasses import dataclass

_SOURCE = re.compile(r"^Catalog source: (.+)$", re.MULTILINE)
_DATASET = re.compile(
    r"^(foods|tools): (\d+) added, (\d+) already there, (\d+) invalid rows", re.MULTILINE
)
_FAILURE = re.compile(r"^Catalog seeding failed: (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Verdict:
    ok: bool
    text: str


def summarize(log: str, *, expect_github: bool) -> Verdict:
    """Judge the latest catalog load found in ``log``."""
    sources = list(_SOURCE.finditer(log))
    latest = log[sources[-1].start() :] if sources else log
    source = sources[-1].group(1).strip() if sources else ""

    failure = _FAILURE.search(latest)
    counts = {
        m.group(1): (int(m.group(2)) + int(m.group(3)), int(m.group(4)))
        for m in _DATASET.finditer(latest)
    }
    if failure:
        return Verdict(False, f"Catalog NOT loaded: {failure.group(1).strip()}")
    if not counts and not source:
        return Verdict(False, "No catalog messages found in the server log.")
    if set(counts) != {"foods", "tools"}:
        return Verdict(False, "Catalog NOT loaded: the server log shows no food and tool counts.")

    loaded = ", ".join(f"{name} {counts[name][0]}" for name in ("foods", "tools"))
    invalid = sum(invalid for _, invalid in counts.values())
    if invalid:
        return Verdict(False, f"Catalog loaded with {invalid} invalid rows: {loaded}")
    if expect_github and not source.startswith("GitHub"):
        where = source or "an unknown source"
        return Verdict(False, f"Catalog loaded, but not from GitHub (used {where}): {loaded}")
    origin = f" from {source}" if source else ""
    return Verdict(True, f"Catalog loaded{origin}: {loaded}")


def main(argv: list[str]) -> int:
    log = sys.stdin.read()
    verdict = summarize(log, expect_github="--expect-github" in argv)
    print(verdict.text)
    return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
