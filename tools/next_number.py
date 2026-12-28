"""The next free number for a bug, a feature or a decision record, across all parallel work.

Sessions work in their own worktrees and branches (decision 0097), so the highest number on one branch is
not the highest one taken: this looks at every local branch and at the files in every worktree (uncommitted
ones too).

    python tools/next_number.py bug        # BUG-076
    python tools/next_number.py feature    # 0007
    python tools/next_number.py decision   # 0098
"""

import re
import subprocess
import sys
from pathlib import Path

KINDS = {
    "bug": (".bugs", re.compile(r"^BUG-(\d{3})-"), "BUG-{:03d}"),
    "feature": (".features", re.compile(r"^(\d{4})-"), "{:04d}"),
    "decision": (".docs/decisions", re.compile(r"^(\d{4})-"), "{:04d}"),
}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def names(folder):
    """File and folder names directly in folder, on every local branch and in every worktree."""
    found = set()
    for ref in git("for-each-ref", "--format=%(refname)", "refs/heads").split():
        found.update(Path(p).name for p in git("ls-tree", "--name-only", ref, folder + "/").split("\n") if p)
    for line in git("worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):]) / folder
            if path.is_dir():
                found.update(p.name for p in path.iterdir())
    return found


def next_number(kind):
    folder, pattern, fmt = KINDS[kind]
    taken = [int(m.group(1)) for n in names(folder) if (m := pattern.match(n))]
    return fmt.format(max(taken, default=0) + 1)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in KINDS:
        sys.exit(f"usage: python tools/next_number.py {'|'.join(KINDS)}")
    print(next_number(sys.argv[1]))
