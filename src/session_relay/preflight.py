"""Fail-closed publication checks of Git index and reachable history."""
import subprocess

from .core import RelayError, findings


def git(project, *args):
    result = subprocess.run(["git", "-C", str(project), *args], capture_output=True, check=False)
    if result.returncode:
        raise RelayError("A Git publication check failed. Check repository access and status.")
    return result.stdout


def forbidden(path):
    parts = path.lower().split("/")
    name = parts[-1]
    return (name == "handoff.md" or ".session-relay" in parts
            or name in {".env", "auth.json", "credentials.json"}
            or (name.startswith(".env.") and name != ".env.example"))


def check(project, history=False):
    issues = []
    checked = set()

    def inspect(path, oid, mode, location):
        if forbidden(path):
            issues.append(f"{location}: forbidden private/runtime file: {path}")
        if mode not in {"100644", "100755"}:
            issues.append(f"{location}: symlinks and submodules require separate review: {path}")
            return
        if oid in checked:
            return
        checked.add(oid)
        size = int(git(project, "cat-file", "-s", oid))
        if size > 2 * 1024 * 1024:
            issues.append(f"{location}: file exceeds automatic review limit: {path}")
            return
        data = git(project, "cat-file", "blob", oid)
        try:
            text = data.decode("utf-8-sig")
            if "\0" in text:
                raise UnicodeError
        except UnicodeError:
            issues.append(f"{location}: binary/non-UTF-8 file requires separate review: {path}")
            return
        for rule, line in findings(text):
            issues.append(f"{location}: {path}:{line}: {rule}")

    for entry in git(project, "ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        metadata, filename = entry.split(b"\t", 1)
        mode, oid, stage = metadata.decode("ascii").split()
        path = filename.decode("utf-8")
        if stage != "0":
            issues.append("index: unresolved merge conflict")
        inspect(path, oid, mode, "index")
    if history:
        revisions = git(project, "rev-list", "--all").decode("ascii").splitlines()
        for revision in revisions:
            for entry in git(project, "ls-tree", "-r", "-z", revision).split(b"\0"):
                if not entry:
                    continue
                metadata, filename = entry.split(b"\t", 1)
                mode, _, oid = metadata.decode("ascii").split()
                inspect(filename.decode("utf-8"), oid, mode, "history " + revision[:12])
    return sorted(set(issues))
