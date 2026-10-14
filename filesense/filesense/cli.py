"""Command-line interface:  filesense <command> --help"""
import argparse
import os
import shutil
import sys
import time
from pathlib import Path

from . import __version__
from .config import ConfigError, default_config, load_config
from .dedupe import KEEP_STRATEGIES, find_duplicates, plan_dedupe
from .defaults import SAMPLE_CONFIG
from .executor import apply_plan, undo_run
from .journal import Journal, default_journal_path
from .planner import build_plan
from .rules import find_rule, render_destination
from .util import human_size, parse_size
from .watcher import Watcher

LOCAL_CONFIG = "filesense.toml"


# ------------------------------------------------------------------ helpers
def _load_config(args):
    if args.config:
        return load_config(args.config)
    if Path(LOCAL_CONFIG).is_file():
        return load_config(LOCAL_CONFIG)
    return default_config()


def _open_journal(args, config):
    path = args.journal or config.settings.journal or os.environ.get("FILESENSE_JOURNAL") or default_journal_path()
    return Journal(Path(path).expanduser())


def _rel(path, base):
    try:
        return str(Path(path).relative_to(base))
    except ValueError:
        return str(path)


def _table(headers, rows):
    if not rows:
        return
    width = max(60, shutil.get_terminal_size((100, 20)).columns)
    sizes = [max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))]
    # shrink the widest text columns (paths) if the table is wider than the terminal
    while sum(sizes) + 3 * len(sizes) > width and max(sizes) > 12:
        sizes[sizes.index(max(sizes))] -= 1
    def fit(text, size):
        text = str(text)
        return text if len(text) <= size else "..." + text[-(size - 3):]
    line = lambda row: "  ".join(fit(c, s).ljust(s) for c, s in zip(row, sizes)).rstrip()  # noqa: E731
    print(line(headers))
    print("  ".join("-" * s for s in sizes))
    for row in rows:
        print(line(row))


def _resolve_folder(args, config):
    """-> (source, target, recursive) from --folder NAME or a SOURCE path (+ --target)."""
    if getattr(args, "folder", None):
        folder = config.folder(args.folder)
        if folder is None:
            names = ", ".join(f.name for f in config.folders) or "none configured"
            raise ConfigError(f"no folder named '{args.folder}' in the config (available: {names})")
        source, target, recursive = folder.source, folder.target, folder.recursive
    elif args.source:
        source, target, recursive = Path(args.source).expanduser(), None, False
    else:
        raise ConfigError("give a SOURCE folder or --folder NAME")
    if args.target:
        target = Path(args.target).expanduser()
    if args.recursive:
        recursive = True
    if not source.is_dir():
        raise ConfigError(f"source folder does not exist: {source}")
    return source.resolve(), (target or source).resolve(), recursive


def _print_plan(plan, limit):
    rows = [(i.rule or "-", _rel(i.src, plan.source), f"{_rel(i.dst, plan.target)}" + (" *" if i.reason else ""),
             human_size(i.size)) for i in plan.actionable]
    _table(("RULE", "FILE", "-> DESTINATION", "SIZE"), rows[:limit])
    if len(rows) > limit:
        print(f"  ... and {len(rows) - limit} more (use --limit to show more)")
    if any(i.reason for i in plan.actionable):
        print("  * renamed to avoid overwriting an existing file")
    summary = plan.summary()
    print(f"\n{summary['files']} file(s), {human_size(summary['bytes'])} to organize; {summary['skipped']} skipped.")
    if summary["skip_reasons"]:
        print("Skipped: " + ", ".join(f"{n} {reason}" for reason, n in summary["skip_reasons"].items()))


def _report(result, journal_hint="undo"):
    if result.run_id is None:
        print("Nothing to do.")
        return 0
    print(f"Done: {result.done} file(s), {human_size(result.bytes)}; {result.failed} failed.")
    for message in result.errors[:10]:
        print(f"  failed: {message}")
    print(f"Run #{result.run_id} recorded. Undo with:  filesense {journal_hint} {result.run_id}")
    return 1 if result.failed else 0


# ----------------------------------------------------------------- commands
def cmd_organize(args):
    config = _load_config(args)
    source, target, recursive = _resolve_folder(args, config)
    plan = build_plan(source, target, config, recursive=recursive, conflict=args.conflict)
    print(f"Source: {source}\nTarget: {target}\n")
    _print_plan(plan, args.limit)
    if not args.apply:
        if plan.actionable:
            print("\nPreview only; nothing was changed. Add --apply to do it (every run can be undone).")
        return 0
    if not plan.actionable:
        return 0
    print()
    return _report(apply_plan(plan, _open_journal(args, config)))


def cmd_watch(args):
    config = _load_config(args)
    source, target, recursive = _resolve_folder(args, config)
    journal = _open_journal(args, config)
    watcher = Watcher(source, target, config, journal, recursive=recursive)
    print(f"Watching {source}  ->  {target}  (every {args.interval:g}s, Ctrl+C to stop)")
    print("Files are organized once they stop changing. Undo any run with: filesense undo RUN_ID")
    try:
        watcher.run(interval=args.interval, on_result=lambda r: print(
            f"[{time.strftime('%H:%M:%S')}] run #{r.run_id}: {r.done} organized, {r.failed} failed"))
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


def cmd_history(args):
    journal = _open_journal(args, _load_config(args))
    runs = journal.runs(args.n)
    if not runs:
        print("No runs recorded yet.")
        return 0
    _table(("RUN", "WHEN (UTC)", "MODE", "FILES", "FAILED", "SIZE", "STATE", "SOURCE"),
           [(r["id"], r["started_at"].replace("T", " ")[:16], r["mode"], r["done"], r["failed"], human_size(r["bytes"]),
             "undone" if r["undone"] else "ok", r["source"]) for r in runs])
    return 0


def cmd_show(args):
    journal = _open_journal(args, _load_config(args))
    run = journal.get_run(args.run_id)
    if run is None:
        raise ConfigError(f"run {args.run_id} not found")
    print(f"Run #{run['id']} ({run['mode']}) started {run['started_at']}  {'[UNDONE]' if run['undone'] else ''}")
    ops = journal.operations(run["id"])
    _table(("STATUS", "RULE", "FROM", "TO", "SIZE"),
           [(o["status"], o["rule"] or "-", _rel(o["src"], run["source"]), _rel(o["dst"], run["target"]), human_size(o["size"])) for o in ops])
    return 0


def cmd_undo(args):
    journal = _open_journal(args, _load_config(args))
    run_id = args.run_id
    if run_id is None:
        last = journal.last_run()
        if last is None:
            print("No runs to undo.")
            return 0
        run_id = last["id"]
    try:
        result = undo_run(journal, run_id)
    except (LookupError, ValueError) as exc:
        raise ConfigError(str(exc)) from exc
    print(f"Run #{run_id}: restored {result.undone} file(s); {result.failed} could not be restored.")
    for message in result.messages[:10]:
        print(f"  {message}")
    return 1 if result.failed else 0


def cmd_dedupe(args):
    config = _load_config(args)
    root = Path(args.path).expanduser()
    if not root.is_dir():
        raise ConfigError(f"folder does not exist: {root}")
    groups = find_duplicates(root, recursive=not args.no_recursive)
    if not groups:
        print("No duplicate files found.")
        return 0
    plan = plan_dedupe(root, groups, keep=args.keep)
    wasted = sum(i.size for i in plan.actionable)
    print(f"Found {len(groups)} group(s) of identical files; {len(plan.actionable)} extra cop(ies) waste {human_size(wasted)}.\n")
    for group in groups[: args.limit]:
        print("  " + "\n  ".join(_rel(p, plan.source) for p, _ in group) + "\n")
    if not args.apply:
        print(f"Preview only. Add --apply to move the extras into {root / '_Duplicates'} (nothing is deleted; undo any time).")
        return 0
    return _report(apply_plan(plan, _open_journal(args, config), mode="dedupe"))


def cmd_check(args):
    config = _load_config(args)
    size, age = parse_size(args.size), args.age_days * 86400
    rule = find_rule(config.rules, args.name, size, age)
    if rule is None:
        print(f"'{args.name}' matches no rule (it would be left alone).")
        return 0
    mtime_ns = int((time.time() - age) * 1e9)
    folder = "/".join(render_destination(rule, args.name, mtime_ns))
    print(f"'{args.name}' ({human_size(size)}) matches rule '{rule.name}' ({rule.action}) -> {folder}/{args.name}")
    return 0


def cmd_init(args):
    path = Path(args.path)
    if path.exists() and not args.force:
        raise ConfigError(f"{path} already exists (use --force to overwrite)")
    path.write_text(SAMPLE_CONFIG, encoding="utf-8")
    print(f"Wrote {path}. Edit the rules, then try:  filesense organize ~/Downloads")
    return 0


def cmd_web(args):
    try:
        from .web import create_app
    except ImportError as exc:
        raise ConfigError("the web dashboard needs Flask:  pip install \"filesense[web]\"") from exc
    config = _load_config(args)
    app = create_app(config=config, journal=_open_journal(args, config), allowed_hosts=[args.host, *args.allow_host])
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: the dashboard has no login. Only expose it on networks you trust.", file=sys.stderr)
    print(f"FileSense dashboard: http://{args.host}:{args.port}  (Ctrl+C to stop)")
    app.run(host=args.host, port=args.port)
    return 0


# ------------------------------------------------------------------- parser
def build_parser():
    parser = argparse.ArgumentParser(prog="filesense", description="Rule-based file organizer with undo.")
    parser.add_argument("--version", action="version", version=f"filesense {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def common(p, folder=False):
        p.add_argument("--config", help=f"rules file (default: ./{LOCAL_CONFIG} if present, else built-in rules)")
        p.add_argument("--journal", help="undo-history database (default: ~/.filesense/journal.sqlite)")
        if folder:
            p.add_argument("source", nargs="?", help="folder to organize")
            p.add_argument("--folder", metavar="NAME", help="use a folder defined in the config file")
            p.add_argument("--target", help="where organized files go (default: inside SOURCE)")
            p.add_argument("--recursive", action="store_true", help="include sub-folders")
        return p

    p = common(sub.add_parser("organize", help="preview (default) or apply the rules to a folder"), folder=True)
    p.add_argument("--apply", action="store_true", help="actually move files (default is a safe preview)")
    p.add_argument("--conflict", choices=("rename", "skip"), help="override the config's conflict policy")
    p.add_argument("--limit", type=int, default=50, help="rows to show in the preview (default 50)")
    p.set_defaults(func=cmd_organize)

    p = common(sub.add_parser("watch", help="keep a folder organized automatically"), folder=True)
    p.add_argument("--interval", type=float, default=5.0, help="seconds between scans (default 5)")
    p.set_defaults(func=cmd_watch)

    p = common(sub.add_parser("history", help="list recent runs"))
    p.add_argument("-n", type=int, default=15, help="how many runs (default 15)")
    p.set_defaults(func=cmd_history)

    p = common(sub.add_parser("show", help="list the files moved in a run"))
    p.add_argument("run_id", type=int)
    p.set_defaults(func=cmd_show)

    p = common(sub.add_parser("undo", help="put a run's files back (default: the latest run)"))
    p.add_argument("run_id", type=int, nargs="?")
    p.set_defaults(func=cmd_undo)

    p = common(sub.add_parser("dedupe", help="find identical files; move extra copies to _Duplicates"))
    p.add_argument("path")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--keep", choices=KEEP_STRATEGIES, default="oldest", help="which copy stays put (default oldest)")
    p.add_argument("--no-recursive", action="store_true")
    p.add_argument("--limit", type=int, default=20, help="groups to list (default 20)")
    p.set_defaults(func=cmd_dedupe)

    p = common(sub.add_parser("check", help="which rule would a file match? (no files needed)"))
    p.add_argument("name", help="file name, e.g. invoice-2026.pdf")
    p.add_argument("--size", default="1MB")
    p.add_argument("--age-days", type=float, default=1.0)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("init", help=f"write a starter {LOCAL_CONFIG}")
    p.add_argument("path", nargs="?", default=LOCAL_CONFIG)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = common(sub.add_parser("web", help="start the local dashboard"))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5000)
    p.add_argument("--allow-host", action="append", default=[], metavar="NAME",
                   help="extra Host header to accept when exposing the dashboard beyond localhost (repeatable)")
    p.set_defaults(func=cmd_web)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
