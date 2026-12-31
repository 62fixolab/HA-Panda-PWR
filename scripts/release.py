#!/usr/bin/env python3
"""Publish a release when the integration changed since the last one."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components" / "panda_pwr" / "manifest.json"
ARCHIVE = "panda_pwr.zip"
IGNORED = (".md", ".jpeg", ".jpg", ".png", ".svg")
COMMIT = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<breaking>!)?: (?P<text>.+)$"
)
LEVELS = ("major", "minor", "patch")


def run(*args, cwd=ROOT):
    done = subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def bump(version, level):
    parts = [int(part) for part in version.split(".")]
    index = LEVELS.index(level)
    return ".".join(
        str(n) for n in [*parts[:index], parts[index] + 1, *[0] * (2 - index)]
    )


def parse(subjects):
    found = [COMMIT.match(subject) for subject in subjects]
    return [m.groupdict() for m in found if m and m["scope"] != "version"]


def level_of(commits):
    if any(c["breaking"] for c in commits):
        return "major"
    return "minor" if any(c["type"] == "feat" for c in commits) else "patch"


def sentence(text):
    return text[0].upper() + text[1:].rstrip(".") + "."


def notes(commits, previous, version, test_version, minimum, body, repository):
    lines = [
        sentence(c["text"])
        for kind in ("feat", "fix", "perf")
        for c in commits
        if c["type"] == kind
    ]
    if any(c["type"] == "build" for c in commits):
        lines.append(
            f"Update the development and test environments (tested with Home Assistant {test_version})."
        )
    if not lines:
        lines.append("Maintenance and internal improvements.")
    head, marker, _ = body.partition("## What's Changed")
    changes = "\n".join(f"- {line}" for line in lines)
    return (
        f"{head if marker else ''}## What's Changed\n\n{changes}\n\n"
        f"The minimum supported Home Assistant version is {minimum}.\n\n"
        f"**Full Changelog**: https://github.com/{repository}/compare/{previous}...{version}\n"
    )


def main():
    level, test_version = sys.argv[1], sys.argv[2]
    dry = "--dry-run" in sys.argv
    repository = os.environ["GITHUB_REPOSITORY"]
    release = json.loads(
        run("gh", "release", "view", "-R", repository, "--json", "tagName,body")
    )
    previous = release["tagName"]
    changed = [
        f
        for f in run("git", "diff", "--name-only", previous, "HEAD").splitlines()
        if not f.endswith(IGNORED)
    ]
    if not changed:
        print(f"Nothing to release since {previous}")
        return
    commits = parse(
        run(
            "git", "log", "--no-merges", "--format=%s", f"{previous}..HEAD"
        ).splitlines()
    )
    version = bump(previous, level_of(commits) if level == "auto" else level)
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    text = notes(
        commits, previous, version, test_version, minimum, release["body"], repository
    )
    print(f"{previous} -> {version}\n\n{text}")
    if dry:
        return
    MANIFEST.write_text(
        re.sub(r'("version": ")[^"]+', rf"\g<1>{version}", MANIFEST.read_text())
    )
    run("git", "commit", "-m", f"feat(version): bump to {version}", "--", str(MANIFEST))
    run("git", "push", "origin", "HEAD:develop")
    commit = run("git", "rev-parse", "HEAD")
    run("git", "checkout", "-B", "main", "origin/main")
    run("git", "merge", "--no-ff", "-m", "Merge branch 'develop'", commit)
    run("git", "push", "origin", "main")
    run("zip", ARCHIVE, "-r", "./", "-x", "*__pycache__*", cwd=MANIFEST.parent)
    target = run("git", "rev-parse", "HEAD")
    run(
        "gh",
        "release",
        "create",
        version,
        str(MANIFEST.parent / ARCHIVE),
        "-R",
        repository,
        "--target",
        target,
        "--title",
        version,
        "--notes",
        text,
        "--latest",
    )


if __name__ == "__main__":
    main()
