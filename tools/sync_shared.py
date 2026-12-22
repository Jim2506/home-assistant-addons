"""Copies the files both add-ons share from shared/ into meal_planner/ and nutrition_tracker/ (decision 0087).

shared/ is the one place to edit them; its paths mirror the add-on folders (shared/app/claude.py goes to
<add-on>/app/claude.py). The copies stay committed, because HA builds each add-on from its own folder.

    python tools/sync_shared.py               copy every changed shared file into both add-ons
    python tools/sync_shared.py --check       only report copies that differ from shared/ (exit 1; CI runs this)
    python tools/sync_shared.py --from meal_planner
                                              take that add-on's changed copies into shared/ first, then sync

A copy that differs from shared/ and was changed after its shared file is not overwritten (it was probably
edited in the add-on by mistake): take it over with --from, or overwrite it with --force.
Line ends are ignored when comparing: checkouts on Windows may convert them.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "shared"
ADDONS = ("meal_planner", "nutrition_tracker")


def shared_files() -> list[str]:
    """The shared files' paths relative to shared/ (and to each add-on), with forward slashes."""
    return sorted(
        p.relative_to(SHARED).as_posix() for p in SHARED.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )


def normal(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def same(a: Path, b: Path) -> bool:
    return a.is_file() and b.is_file() and normal(a.read_bytes()) == normal(b.read_bytes())


def differing(addon: str) -> list[str]:
    """Shared files whose copy in the add-on is missing or differs from shared/."""
    return [name for name in shared_files() if not same(SHARED / name, ROOT / addon / name)]


def take_from(addon: str) -> list[str]:
    """Copies the add-on's differing copies into shared/; returns their names."""
    taken = []
    for name in differing(addon):
        copy = ROOT / addon / name
        if copy.is_file():
            (SHARED / name).write_bytes(copy.read_bytes())
            taken.append(name)
    return taken


def sync(force: bool = False) -> tuple[list[str], list[str]]:
    """Copies shared/ into both add-ons; returns (updated, refused) as "<add-on>/<path>"."""
    updated, refused = [], []
    for addon in ADDONS:
        for name in differing(addon):
            source, copy = SHARED / name, ROOT / addon / name
            if copy.is_file() and copy.stat().st_mtime > source.stat().st_mtime and not force:
                refused.append(f"{addon}/{name}")
                continue
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(source.read_bytes())
            updated.append(f"{addon}/{name}")
    return updated, refused


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report copies that differ from shared/")
    parser.add_argument("--from", dest="source", choices=ADDONS, help="take this add-on's changed copies into shared/ first")
    parser.add_argument("--force", action="store_true", help="overwrite copies even when they were changed later")
    args = parser.parse_args(argv)
    if not SHARED.is_dir() or not shared_files():
        print(f"{SHARED} is missing or empty", file=sys.stderr)
        return 2
    if args.check:
        stale = [f"{addon}/{name}" for addon in ADDONS for name in differing(addon)]
        for path in stale:
            print(f"differs from shared/: {path}")
        if stale:
            print("Edit the file in shared/ and run: python tools/sync_shared.py", file=sys.stderr)
            return 1
        print(f"{len(shared_files())} shared files, the same in both add-ons")
        return 0
    if args.source:
        for name in take_from(args.source):
            print(f"taken into shared/: {args.source}/{name}")
    updated, refused = sync(force=args.force)
    for path in updated:
        print(f"updated: {path}")
    for path in refused:
        print(f"not overwritten, changed after shared/: {path} (use --from or --force)", file=sys.stderr)
    if not updated and not refused:
        print("nothing to do")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
