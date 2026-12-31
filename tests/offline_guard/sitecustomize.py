"""Inherited by Python test children: block network and nonlocal processes."""
import os
from pathlib import Path
import shlex
import sys

GIT_COMMANDS = {"init", "config", "add", "commit", "rm", "cat-file",
                "ls-files", "rev-list", "ls-tree"}


def audit(event, args):
    if event.startswith("socket.") or event in {"os.system", "os.startfile", "os.startfile/2"}:
        raise RuntimeError("Offline test guard blocked network or application dispatch.")
    if event == "subprocess.Popen":
        executable, arguments = args[:2]
        if isinstance(arguments, str):
            arguments = [part.strip(chr(34)) for part in shlex.split(arguments, posix=False)]
        executable = executable or arguments[0]
        python = os.path.normcase(os.path.abspath(executable)) == os.path.normcase(sys.executable)
        git = (Path(executable).name.lower() in {"git", "git.exe"}
               and isinstance(arguments, (list, tuple)) and len(arguments) >= 4
               and arguments[1] == "-C" and arguments[3] in GIT_COMMANDS)
        if not python and not git:
            raise RuntimeError("Offline test guard blocked a nonlocal process.")


sys.addaudithook(audit)
