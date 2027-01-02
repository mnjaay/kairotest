"""Command-line interface: kairotest <command>."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_project


def _utf8_console():
    for stream in (sys.stdout, sys.stderr):
        if stream.encoding and stream.encoding.lower() != "utf-8":
            try:
                stream.reconfigure(encoding="utf-8")
            except AttributeError:
                pass


def cmd_init(args) -> int:
    from importlib.resources import files
    target = Path(args.directory).resolve()
    template = files("kairotest") / "templates" / args.type
    target.mkdir(parents=True, exist_ok=True)
    created = []

    def copy(src, dst: Path):
        for item in src.iterdir():
            out = dst / item.name
            if item.is_dir():
                out.mkdir(exist_ok=True)
                copy(item, out)
            elif out.exists() and not args.force:
                print(f"   already exists, kept: {out.relative_to(target)}")
            else:
                out.write_bytes(item.read_bytes())
                created.append(out.relative_to(target))

    copy(template, target)
    for p in created:
        print(f"   created: {p}")
    print(f"\n{args.type.capitalize()} project initialized in {target}.")
    print("Next steps: edit kairotest.yaml and test_cases.yaml, then run "
          "'kairotest list' and 'kairotest run --env <name>'.")
    return 0


def cmd_sync(args) -> int:
    from .campaign import open_project_db, sync
    project = load_project(args.project)
    db, engine = open_project_db(project)
    report = sync(project, db, engine)
    for key, names in report.items():
        if names:
            print(f"   {key}: {', '.join(names)}")
    print(f"Database synchronized: {len(project.test_cases)} cases in test_cases.yaml "
          f"({project.database})")
    return 0


def cmd_list(args) -> int:
    from .campaign import open_project_db, print_order, sync
    project = load_project(args.project)
    db, engine = open_project_db(project)
    sync(project, db, engine)
    env = args.env
    if env is None and len(project.environments) == 1:
        env = next(iter(project.environments))
    if env is not None and env not in project.environments:
        project.environment(env)   # raises: unknown environment
    cases = engine.prioritize(db.active_cases(args.feature, env))
    print_order(cases, project.critical_threshold)
    print(f"\n   Scores       : " + (f"learned in '{env}'" if env else
          "expert scores (use --env NAME for the scores learned in an environment)"))
    print(f"   Features     : {', '.join(db.features())}")
    print(f"   Environments : {', '.join(f'{n} ({e.type})' for n, e in project.environments.items())}")
    for name, e in project.environments.items():
        if e.missing_vars:
            print(f"   [warning] '{name}' cannot run, missing variable(s): {', '.join(e.missing_vars)}")
    return 0


def cmd_run(args) -> int:
    from .campaign import run_campaign
    project = load_project(args.project)
    result = run_campaign(project, args.env, feature=args.feature, dry_run=args.dry_run)
    if result is None:
        return 0
    if result.gate.blocking and not args.no_gate:
        return 1
    return 0


def cmd_history(args) -> int:
    from .campaign import open_project_db
    project = load_project(args.project)
    db, _ = open_project_db(project)
    rows = db.campaigns(args.limit)
    if not rows:
        print("No campaign recorded yet.")
    for cid, env, started, dur, n, ok, ko, blocking, _report in rows:
        gate = {None: "unknown", 0: "passed", 1: "blocking"}[blocking]
        unverified = (n or 0) - (ok or 0) - (ko or 0)
        note = f"  ({unverified} not verified)" if unverified else ""
        duration = f"{dur}s" if dur is not None else "-"
        print(f"   #{cid:<4} {started}  {env:<10} {ok}/{n} passed  {duration:>5}  gate {gate}{note}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kairotest",
        description="Risk-based, self-adjusting test campaigns for Robot Framework (web and mobile).")
    p.add_argument("--version", action="version", version=f"kairotest {__version__}")
    p.add_argument("-p", "--project", default=".", help="project directory (default: current directory)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init", help="create a project from a template")
    s.add_argument("type", choices=["web", "mobile"])
    s.add_argument("directory", nargs="?", default=".")
    s.add_argument("--force", action="store_true", help="overwrite existing files")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("sync", help="synchronize the database with test_cases.yaml")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("list", help="show the current priority order")
    s.add_argument("-e", "--env", help="use the scores learned in this environment")
    s.add_argument("-f", "--feature", "-m", "--module", dest="feature", help="only this feature")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("run", help="run a campaign")
    s.add_argument("-e", "--env", required=True, help="environment from kairotest.yaml")
    s.add_argument("-f", "--feature", "-m", "--module", dest="feature", help="only this feature")
    s.add_argument("--dry-run", action="store_true", help="show the order without running")
    s.add_argument("--no-gate", action="store_true",
                   help="exit with 0 even when the quality gate is blocking")
    s.set_defaults(func=cmd_run)

    s = sub.add_parser("history", help="latest campaigns")
    s.add_argument("-n", "--limit", type=int, default=20)
    s.set_defaults(func=cmd_history)
    return p


def main(argv=None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
