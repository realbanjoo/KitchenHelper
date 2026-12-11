"""Command-line interface. Exit codes: 0 success/pass, 1 check failed, 2 usage or input error."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import contract as contracts
from . import ecc, policy, release, scaffold, sync, verify
from .common import FACTORY_ROOT, FactoryError, factory_version, load_document, write_json
from .schemas import errors_for


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2))


def cmd_validate(args: argparse.Namespace) -> int:
    requirements = None
    if args.requirements:
        requirements = contracts.load_requirements(Path(args.requirements))
        if requirements is None:
            raise FactoryError(f"requirements file not found: {args.requirements}")
    failed = False
    for name in args.files:
        doc = load_document(Path(name))
        schema_id = doc.get("schema") if isinstance(doc, dict) else None
        if schema_id == contracts.CONTRACT_SCHEMA:
            errs = contracts.validate_contract(doc, requirements)
        elif schema_id == contracts.REQUIREMENTS_SCHEMA:
            errs = contracts.validate_requirements(doc)
        elif schema_id == policy.MANIFEST_SCHEMA:
            errs = errors_for(doc)
            if not errs:
                try:
                    policy.resolve(doc)
                except FactoryError as exc:
                    errs = [str(exc)]
        else:
            errs = errors_for(doc)
        if errs:
            failed = True
            print(f"INVALID {name}")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"valid   {name} ({schema_id})")
    return 1 if failed else 0


def cmd_init(args: argparse.Namespace) -> int:
    report = scaffold.init(Path(args.dest), args.name, args.factory_repo)
    print(f"created product {args.name!r} in {args.dest} ({len(report['added'])} Factory files vendored)")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    product = Path(args.product)
    if args.check:
        pol = policy.resolve(policy.load_manifest(product))
        problems = sync.lock_drift(product, pol.harness_files) + sync.source_drift(product, pol)
        for p in problems:
            print(p)
        print("in sync" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    report = sync.sync(product)
    for key in ("added", "updated", "removed"):
        for path in report[key]:
            print(f"{key:8} {path}")
    print(f"sync complete: {len(report['unchanged'])} unchanged")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    ev = verify.verify(Path(args.product), base=args.base, contract_arg=args.contract, policy_from=args.policy_from)
    if args.out:
        write_json(Path(args.out), ev)
    summary = verify.summary_markdown(ev)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(summary)
    print(summary)
    return 0 if ev["verdict"] == "pass" else 1


def cmd_release_check(args: argparse.Namespace) -> int:
    decision = release.release_check(
        Path(args.evidence),
        args.commit,
        Path(args.product),
        contract_path=args.contract,
        artifacts=[Path(a) for a in args.artifact],
        allow_no_contract=args.allow_no_contract,
    )
    if args.out:
        write_json(Path(args.out), decision)
    _print_json(decision)
    return 0 if decision["decision"] == "authorized" else 1


def cmd_ecc(args: argparse.Namespace) -> int:
    if args.ecc_command == "check":
        problems = ecc.check()
        for p in problems:
            print(p)
        print("vendored ECC matches ecc.lock" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    lock = ecc.vendor(Path(args.from_checkout))
    print(f"vendored {len(lock['files'])} files from ECC {lock['upstream']['commit']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="factory", description="Personal AI Software Engineering Factory CLI")
    p.add_argument("--version", action="version", version=f"factory {factory_version()} ({FACTORY_ROOT})")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("validate", help="validate Factory documents against their schemas and semantics")
    s.add_argument("files", nargs="+")
    s.add_argument("--requirements", help="product requirements file for contract traceability checks")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("init", help="create a product repository from the reference template")
    s.add_argument("dest")
    s.add_argument("--name", required=True)
    s.add_argument("--factory-repo", default="OWNER/factory-engineering", help="owner/repo of this Factory on GitHub")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("sync", help="vendor the product's selected capabilities (or --check for drift)")
    s.add_argument("--product", default=".")
    s.add_argument("--check", action="store_true")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("verify", help="run the product quality policy and produce evidence")
    s.add_argument("--product", default=".")
    s.add_argument("--base", help="base commit/ref of the change (enables change-set checks)")
    s.add_argument("--contract", default="auto", help="contract path relative to the product, or 'auto'")
    s.add_argument("--policy-from", choices=["base", "worktree"], default="base")
    s.add_argument("--out", help="write evidence JSON here")
    s.add_argument("--summary", help="append the Markdown summary to this file (e.g. $GITHUB_STEP_SUMMARY)")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("release-check", help="decide release authorization from evidence")
    s.add_argument("--evidence", required=True)
    s.add_argument("--commit", required=True)
    s.add_argument("--product", default=".")
    s.add_argument("--contract")
    s.add_argument("--artifact", action="append", default=[])
    s.add_argument("--allow-no-contract", action="store_true")
    s.add_argument("--out")
    s.set_defaults(func=cmd_release_check)

    s = sub.add_parser("ecc", help="manage the pinned ECC subset")
    esub = s.add_subparsers(dest="ecc_command", required=True)
    esub.add_parser("check", help="verify vendored ECC files against ecc.lock")
    v = esub.add_parser("vendor", help="re-vendor from an ECC checkout at the pinned commit")
    v.add_argument("--from", dest="from_checkout", required=True)
    s.set_defaults(func=cmd_ecc)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except FactoryError as exc:
        print(f"factory: error: {exc}", file=sys.stderr)
        return 2
