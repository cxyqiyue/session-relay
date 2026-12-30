"""Command line entry points. No outbound requests except explicit start/doctor."""
import argparse
from pathlib import Path
import sys

from . import __version__
from .core import RelayError, atomic_write, handoff, read_text, resume_prompt, validate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="Existing target project root")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("validate", help="Validate local HANDOFF.md without printing its contents")
    write = commands.add_parser("write", help="Validate an existing draft and atomically copy it to HANDOFF.md")
    write.add_argument("--input", required=True, type=Path)
    commands.add_parser("prompt", help="Print the complete validated handoff for manual transfer")
    commands.add_parser("hook", help="Read one optional Codex hook payload from stdin")
    start = commands.add_parser("start", help="Create one independent read-only Codex thread; may incur normal usage")
    start.add_argument("--confirm-send", action="store_true", help="Explicitly authorize sending this handoff through Codex")
    start.add_argument("--timeout", type=int, default=90)
    commands.add_parser("doctor", help="Initialize the installed Codex App Server; no model turn or handoff sent")
    preflight = commands.add_parser("preflight", help="Scan the complete Git index for private files and likely secrets")
    preflight.add_argument("--history", action="store_true", help="Also scan all reachable committed trees")
    args = parser.parse_args(argv)
    if args.action == "hook":
        from .hooks import run
        return run()
    try:
        project = args.project.resolve(strict=True)
        if not project.is_dir():
            raise RelayError("Project must be an existing directory.")
        if args.action == "validate":
            handoff(project)
            print("Handoff is valid.")
        elif args.action == "write":
            text = validate(read_text(args.input))
            atomic_write(project / "HANDOFF.md", text)
            print("Validated HANDOFF.md written locally. Do not stage or publish it.")
        elif args.action == "prompt":
            print(resume_prompt(project))
        elif args.action == "doctor":
            from .appserver import Client
            with Client(timeout=20):
                pass
            print("Codex App Server initialization passed; no model turn started.")
        elif args.action == "start":
            if not args.confirm_send:
                raise RelayError("start requires --confirm-send to authorize one handoff request.")
            if not 1 <= args.timeout <= 300:
                raise RelayError("Timeout must be between 1 and 300 seconds.")
            from .appserver import start as relay
            receipt = relay(project, timeout=args.timeout)
            print("Read-only handoff turn completed. Thread: " + receipt["thread_id"])
            print("The Desktop UI was not switched. See the local .session-relay receipt.")
        elif args.action == "preflight":
            from .preflight import check
            issues = check(project, history=args.history)
            if issues:
                for issue in issues:
                    print(issue, file=sys.stderr)
                return 1
            print("Publication scan passed for the Git index" + (" and reachable history." if args.history else "."))
        return 0
    except RelayError as exc:
        print("session-relay: " + str(exc), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError):
        print("session-relay: local operation failed; inspect paths, encoding and permissions.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
