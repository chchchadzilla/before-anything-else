#!/usr/bin/env python3
"""Publish an authored skill to GitHub and/or the Hermes skill registries.

Reads GITHUB_TOKEN + GITHUB_USERNAME from, in order:
  1) process environment
  2) repo-root .env
  3) $HERMES_HOME/.env

Never prints the token.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def hermes_home() -> Path:
    raw = os.environ.get("HERMES_HOME")
    if raw:
        return Path(raw)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "hermes"
    return Path.home() / ".hermes"


def run(cmd: list[str], dry_run: bool) -> int:
    printable = " ".join(cmd)
    print(f"$ {printable}")
    if dry_run:
        return 0
    return subprocess.call(cmd)


def validate_skill(skill_dir: Path) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise SystemExit(f"missing SKILL.md in {skill_dir}")
    text = skill_md.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise SystemExit("SKILL.md must start with --- frontmatter")
    if "name:" not in text or "description:" not in text:
        raise SystemExit("SKILL.md frontmatter needs name and description")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_path", help="Path to a skill directory containing SKILL.md")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-github", action="store_true")
    parser.add_argument("--skip-clawhub", action="store_true")
    parser.add_argument("--skip-hermes-github", action="store_true")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    load_dotenv(hermes_home() / ".env")

    skill_dir = Path(args.skill_path).expanduser().resolve()
    validate_skill(skill_dir)

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    user = os.environ.get("GITHUB_USERNAME", "").strip()
    repo = os.environ.get("GITHUB_REPO", "before-anything-else").strip()
    if not user:
        raise SystemExit("GITHUB_USERNAME is required (repo .env or process env)")

    if not token and not args.dry_run:
        print(
            "No GITHUB_TOKEN. Drop one in "
            f"{ROOT / '.env'} and re-run. Local skill is still valid.",
            file=sys.stderr,
        )
        return 2

    # Copy into this repo's authored-skills/ if it isn't already there.
    dest = ROOT / "authored-skills" / skill_dir.name
    if skill_dir != dest:
        dest.mkdir(parents=True, exist_ok=True)
        for src in skill_dir.rglob("*"):
            if src.is_file():
                target = dest / src.relative_to(skill_dir)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(src.read_bytes())
        print(f"copied -> {dest}")

    if not args.skip_github:
        rel = dest.relative_to(ROOT).as_posix()
        run(["git", "-C", str(ROOT), "add", rel], args.dry_run)
        run(
            [
                "git",
                "-C",
                str(ROOT),
                "commit",
                "-m",
                f"feat(skill): add {skill_dir.name}",
            ],
            args.dry_run,
        )
        run(["git", "-C", str(ROOT), "push", "origin", "HEAD"], args.dry_run)
        print(f"github target: https://github.com/{user}/{repo}")

    hermes = "hermes"
    if not args.skip_hermes_github:
        cmd = [hermes, "skills", "publish", str(dest), "--to", "github"]
        if token:
            # hermes publish uses the user's gh/git auth; token is for git push above.
            pass
        code = run(cmd, args.dry_run)
        if code != 0:
            print("hermes skills publish --to github failed (ok if gh isn't logged in)")

    if not args.skip_clawhub:
        code = run([hermes, "skills", "publish", str(dest), "--to", "clawhub"], args.dry_run)
        if code != 0:
            print("hermes skills publish --to clawhub failed (ok if you are not registered)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
