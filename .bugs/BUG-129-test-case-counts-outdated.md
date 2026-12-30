# BUG-129 — The case counts in `.tests/README.md` don't match the files

- **Add-on:** both (test cases, not shipped)
- **Severity:** low
- **Status:** open (confirmed by counting)
- **Found:** 2026-12-30, by the verification of feature 0010 at commit `f3242f4`; already so at `4616df0`
- **Test cases:** not applicable

## What happens
`.tests/README.md` lists 18 cases for NT-GOAL, 31 for NT-ADD and 22 for X-UI; the files have 21, 32 and 23. The totals and the "Not automated" column are off with them.

## Steps to reproduce
Count the `### ` case headings and the `**Automated:** none` lines per file in `.tests/`.

## Expected
The numbers match the files.

## Cause
The README wasn't updated when cases were added.

## Fix idea
- Count all three folders again and correct the tables, or drop the counts, or add a small check that counts them.
- Release: none (docs).
