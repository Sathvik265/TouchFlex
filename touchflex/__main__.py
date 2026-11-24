"""touchflex CLI.

  python3 -m touchflex serve [--port 8765] [--no-watch]   UI + URL watcher (LaunchAgent runs this)
  python3 -m touchflex apply                              compile profiles.json -> MTMR items.json
  python3 -m touchflex compile [-o FILE]                  print / save items.json without installing
  python3 -m touchflex validate [FILE]                    validate a profiles file
  python3 -m touchflex status                             MTMR version, paths, backups
  python3 -m touchflex restore                            put the original items.json back
"""
import argparse
import json
import logging
import sys

from . import compiler, mtmr, schema, store
from .engine import ENGINE


def main(argv=None):
    ap = argparse.ArgumentParser(prog="touchflex")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-watch", action="store_true", help="disable the browser URL watcher")
    s.add_argument("-v", "--verbose", action="store_true")
    sub.add_parser("apply")
    c = sub.add_parser("compile")
    c.add_argument("-o", "--output")
    v = sub.add_parser("validate")
    v.add_argument("file", nargs="?")
    sub.add_parser("status")
    sub.add_parser("restore")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.cmd == "serve":
            from .server import serve
            serve(args.port, watch=not args.no_watch)
        elif args.cmd == "apply":
            print(json.dumps(ENGINE.apply(user=True)))
        elif args.cmd == "compile":
            data = ENGINE.compiled_bytes(overrides={})
            if args.output:
                with open(args.output, "wb") as f:
                    f.write(data)
            else:
                sys.stdout.write(data.decode("utf-8"))
        elif args.cmd == "validate":
            if args.file:
                with open(args.file, encoding="utf-8") as f:
                    st = schema.normalize_store(json.load(f))
            else:
                st = store.load()
            items = compiler.compile_items(st)
            problems = mtmr.validate_items(items)
            if problems:
                print("\n".join(problems))
                return 1
            icu = mtmr.regex_check({i["matchAppId"] for i in items})
            print(f"OK: {len(st['profiles'])} profiles, {len(items)} MTMR items"
                  f"{', regexes verified with ICU' if icu else ''}")
        elif args.cmd == "status":
            print(json.dumps(mtmr.status(), indent=2))
        elif args.cmd == "restore":
            print(json.dumps(ENGINE.restore()))
    except schema.ValidationError as e:
        print("validation failed:\n  " + "\n  ".join(e.problems), file=sys.stderr)
        return 2
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
