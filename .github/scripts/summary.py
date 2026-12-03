#!/usr/bin/env python3
"""Builds one Markdown summary from the results-*.tsv files written by run-matrix.sh (one per JDK).

    python3 .github/scripts/summary.py <directory with results-*.tsv>

One table per reproducer: a row per JDK, a column per JVM option set. A cell is "pass" when no run gave a wrong
result or crashed; otherwise it shows the counts in bold.
"""
import csv
import glob
import os
import re
import sys

OPTIONS = ["", "-XX:-EliminateAllocations", "-XX:-DoEscapeAnalysis"]
CLASSES = [
    ("Repro", "primary reproducer"),
    ("ReproCrash26", "without the loop over the copied list"),
    ("ReproNoString", "ReproCrash26 without the string allocation"),
]


def version_key(version):
    return [int(part) for part in re.findall(r"\d+", version)]


def cell(row):
    if row is None:
        return "not run"
    parts = []
    runs = row["runs"]
    if int(row["wrong"]):
        parts.append(f"**wrong {row['wrong']}/{runs}**")
    if int(row["crash"]):
        parts.append(f"**crash {row['crash']}/{runs}**")
    if row["other"].strip():
        parts.append(f"other exit codes: {row['other'].strip()}")
    return ", ".join(parts) if parts else f"pass {runs}/{runs}"


def main():
    rows = []
    for path in glob.glob(os.path.join(sys.argv[1], "**", "results-*.tsv"), recursive=True):
        with open(path, newline="") as f:
            rows.extend(csv.DictReader(f, delimiter="\t"))
    if not rows:
        print("No results found.")
        return

    jdks = sorted({row["jdk"] for row in rows}, key=version_key)
    platform = sorted({f"{row['os']} {row['arch']}" for row in rows})
    by_key = {(row["jdk"], row["class"], row["options"]): row for row in rows}

    print(f"## Consolidated results ({', '.join(platform)})")
    print()
    print("Wrong = exit code 97 (field read back as `null`), crash = JVM crash (exit code 134). "
          "Per-JDK details are in the job summaries below.")
    print()
    for class_name, description in CLASSES:
        print(f"### `{class_name}` — {description}")
        print()
        print("| JDK | " + " | ".join(f"`{option}`" if option else "default" for option in OPTIONS) + " |")
        print("|---|" + "---|" * len(OPTIONS))
        for jdk in jdks:
            print(f"| {jdk} | " + " | ".join(cell(by_key.get((jdk, class_name, option))) for option in OPTIONS) + " |")
        print()


if __name__ == "__main__":
    main()
