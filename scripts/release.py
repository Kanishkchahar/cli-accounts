"""Prepare the version and changelog locally, or extract release notes in CI."""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "bin/cli_accounts_core.py"
LOG = ROOT / "CHANGELOG.md"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="vMAJOR.MINOR.PATCH")
    parser.add_argument("--notes", action="store_true", help="Only print release notes")
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.tag):
        parser.error("Expected a stable vMAJOR.MINOR.PATCH tag")
    version = args.tag[1:]
    source = CORE.read_text()
    current = re.search(r'^VERSION = "([0-9.]+)"$', source, re.M)[1]
    changelog = LOG.read_text()
    heading = f"## {version}\n"
    if args.notes:
        notes = changelog.partition(heading)[2].split("\n## ", 1)[0].strip()
        if current != version or not notes:
            parser.error("Tag, version and changelog must match")
        print(notes)
        return
    if tuple(map(int, version.split("."))) <= tuple(map(int, current.split("."))):
        parser.error("Choose a higher version")
    before, marker, tail = changelog.partition("## Unreleased\n")
    if not marker or heading in changelog:
        parser.error("Check the Unreleased and version headings")
    notes, _, history = tail.partition("\n## ")
    if not notes.strip():
        notes = subprocess.check_output(
            ["git", "log", "--no-merges", "--format=- %s", f"v{current}..HEAD"],
            cwd=ROOT,
            text=True,
        )
    if not notes.strip() or not history:
        parser.error("Missing release notes or changelog history")
    LOG.write_text(f"{before}{marker}\n{heading}\n{notes.strip()}\n\n## {history}")
    CORE.write_text(
        source.replace(f'VERSION = "{current}"', f'VERSION = "{version}"', 1)
    )
    print(f"Prepared {args.tag}. Review the changelog and version before tagging.")


if __name__ == "__main__":
    main()
