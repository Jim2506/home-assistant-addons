"""Do the counts in .tests/README.md match the manual test cases (BUG-129)?

Counts the cases ("### <ID> — <title>") of every file in .tests/<folder>/ and compares them with the tables in
the README: per file the ID prefixes and the cases; per folder and in total the files, the cases, the P1 cases and
those "Not automated" (**Automated:** none). It also names IDs used twice. Exit 1 with one line per difference.

    python tools/check_test_cases.py   # stdlib only; CI runs it
"""
import re
import sys
from collections import Counter
from pathlib import Path

TESTS = Path(__file__).resolve().parent.parent / ".tests"
CASE = re.compile(r"^### (([A-Z]+-[A-Z]+)-\d{3}) ")


def read_cases(path):
    """[(id, prefix, is P1, not automated)] of one file; a "### " heading that is no case is an error."""
    cases = []
    for part in re.split(r"^(?=### )", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        case = CASE.match(part)
        if not case:
            sys.exit(f"{path.relative_to(TESTS.parent)}: not a case heading: {part.splitlines()[0]}")
        cases.append((case[1], case[2], "**Priority:** P1" in part, "**Automated:** none" in part))
    return cases


def readme_rows():
    """{first cell without markup: the other cells} of the README's tables."""
    rows = {}
    for line in (TESTS / "README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| "):
            first, *others = [cell.strip().strip("*") for cell in line.strip().strip("|").split("|")]
            link = re.fullmatch(r"\[[^\]]+\]\(([^)]+)\)", first)
            rows[link[1] if link else first] = others
    return rows


def main():
    rows, problems, ids, total = readme_rows(), [], Counter(), [0, 0, 0, 0]

    def compare(row, what, expected):
        found = rows.get(row, [])[-len(expected):]
        if found != expected:
            problems.append(f"{row}: {what} should be {' | '.join(expected)}, the README has {' | '.join(found) or 'no row'}")

    for folder in sorted(p for p in TESTS.iterdir() if p.is_dir()):
        counts = [0, 0, 0, 0]
        for path in sorted(folder.glob("*.md")):
            cases = read_cases(path)
            ids.update(case[0] for case in cases)
            prefixes = ", ".join(dict.fromkeys(case[1] for case in cases))
            compare(f"{folder.name}/{path.name}", "IDs | Cases", [prefixes, str(len(cases))])
            counts = [a + b for a, b in zip(counts, (1, len(cases), sum(c[2] for c in cases), sum(c[3] for c in cases)), strict=True)]
        compare(f"{folder.name}/", "Files | Cases | P1 | Not automated", [str(n) for n in counts])
        total = [a + b for a, b in zip(total, counts, strict=True)]
    compare("Total", "Files | Cases | P1 | Not automated", [str(n) for n in total])
    problems += [f"{case} is used {n} times" for case, n in ids.items() if n > 1]
    for row in rows:
        if row.endswith(".md") and not (TESTS / row).is_file():
            problems.append(f"{row}: in the README, but there is no such file")
    if problems:
        print(*problems, "Correct the tables in .tests/README.md.", sep="\n")
        return 1
    print(f"{total[1]} test cases in {total[0]} files, as .tests/README.md says")
    return 0


if __name__ == "__main__":
    sys.exit(main())
