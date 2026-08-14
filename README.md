# Before Anything Else

<p align="center">
  <img src="assets/banner.png" alt="BEFORE ANYTHING ELSE — Hermes pre_llm_call router" width="100%">
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-0f172a?style=flat-square">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Hermes plugin" src="https://img.shields.io/badge/hermes-plugin-c9a227?style=flat-square">
  <img alt="Hook: pre_llm_call" src="https://img.shields.io/badge/hook-pre__llm__call-111827?style=flat-square">
  <img alt="Platforms" src="https://img.shields.io/badge/os-Windows%20%7C%20macOS%20%7C%20Linux-555?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-unittest-2ea44f?style=flat-square">
</p>

Hermes plugin that runs on every user turn, before the model picks tools.

It scores the prompt against installed skills and user-facing plugins, then injects a short mandatory brief:

- load these skills with `skill_view` now
- or, if nothing fits / the last reply was below bar, author a better skill, retry, and compare

This is not a Hermes inbound webhook. Webhooks start a new agent run when an external service POSTs in. They do not intercept an existing chat. The intercept that fires first on every turn is `pre_llm_call`.

Authored by Chad Keith.

## Why a plugin and not a skill

Skills run only if the model loads them. Official Hermes skill rules also reject router / hub skills. A plugin hook is the supported primitive that fires whether the model feels like it or not.

```
user message
   │
   ▼
pre_llm_call  ← this plugin (automatic)
   │  injects a BEFORE-ANYTHING-ELSE block into the user message
   ▼
model starts the tool loop  (system prompt unchanged, prompt cache intact)
   │
   ▼
post_llm_call  ← quality sniff
   │  if the reply looks like a plan instead of work, arm a retry for next turn
   ▼
done
```

`post_llm_call` cannot rewrite the same turn. Hermes ignores its return value. A second `hermes chat` spawned from the hook would recurse. A below-bar reply writes `pending_retry.json`; the next turn injects the author / retry / compare procedure.

## Requirements

- Hermes Agent (`hermes` on PATH)
- Python 3.11+ (bundled with Hermes)
- Windows, macOS, or Linux
- Optional: a GitHub token, only if publishing skills

## Install

From GitHub:

```bash
hermes plugins install https://github.com/chchchadzilla/before-anything-else --enable
```

Or clone and link:

```bash
git clone https://github.com/chchchadzilla/before-anything-else.git
```

Windows (Command Prompt or PowerShell):

```bat
mklink /J "%LOCALAPPDATA%\hermes\plugins\before-anything-else" "C:\path\to\before-anything-else"
```

macOS / Linux:

```bash
mkdir -p "${HERMES_HOME:-$HOME/.hermes}/plugins"
ln -s /path/to/before-anything-else "${HERMES_HOME:-$HOME/.hermes}/plugins/before-anything-else"
```

Then:

```bash
hermes plugins enable before-anything-else
hermes plugins list
hermes plugins doctor before-anything-else
```

Restart Hermes. Plugins load at process start.

## Usage

After a restart, every real task should `skill_view` matched skills before other tools. Greetings and slash commands inject nothing.

In-session dump of the last routing decision:

```text
/bae
```

Decision log (created at runtime, not part of the repo):

```text
$HERMES_HOME/before-anything-else/decisions.jsonl
```

On Windows without `HERMES_HOME`, that is `%LOCALAPPDATA%\hermes\before-anything-else\decisions.jsonl`.

## Repo layout

```text
before-anything-else/
├── plugin.yaml                         # Hermes manifest
├── __init__.py                         # register() — hooks + /bae + bundled skill
├── router.py                           # catalog + matcher (no LLM, stdlib only)
├── quality.py                          # post-turn "was this actually done?" sniff
├── state.py                            # decision log + pending retry file
├── skills/before-anything-else/SKILL.md
├── authored-skills/                    # skills created by the retry loop land here
├── scripts/publish_skill.py            # git push + hermes skills publish
├── tests/test_router.py
├── assets/banner.png
├── .env.example                        # copy to .env — never commit .env
├── .gitignore
├── LICENSE                             # MIT
└── README.md
```

## Matcher

On every turn the hook walks:

- `$HERMES_HOME/skills/**/SKILL.md`
- this repo’s `skills/` and `authored-skills/`
- bundled `hermes-agent/skills` and `optional-skills` if that checkout exists
- user-facing `plugin.yaml` files (skips platform / image / video / memory backends)

It tokenizes the prompt, scores name / description / tags, and keeps the top hits above `BAE_MIN_SCORE` (default `2.5`), capped at `BAE_MAX_SKILLS` (default `5`).

It does not call an LLM inside the hook. An extra model call on every message would add latency, cost, and a re-entry risk. The official skill index is already in the system prompt; this hook forces the load.

A task with no decent match sets `GAP`. A match whose description is a stub can also set `GAP`.

## Quality retry

`quality.py` flags replies that look like:

- an action request answered with “I would / you could / here’s a plan”
- an action request with a tiny final answer
- a “write a skill” request with no fenced content

If flagged, the next user message gets a `QUALITY RETRY` block. The bundled procedure skill (`plugin:before-anything-else`) says: author with `skill_manage`, copy into `authored-skills/`, redo the task, compare, then publish if credentials exist.

## Publishing skills

1. Copy `.env.example` to `.env` in the repo root (gitignored).

```env
GITHUB_TOKEN=
GITHUB_USERNAME=your-github-username
GITHUB_REPO=before-anything-else
```

Token scopes: `repo` (classic) or Contents + Metadata on that repo (fine-grained).

2. First push of this plugin, from the clone:

```bash
git remote add origin https://github.com/<owner>/before-anything-else.git
git push -u origin HEAD
```

SSH equivalent: `git@github.com:<owner>/before-anything-else.git`.

3. When the retry loop authors a new skill:

```bash
python scripts/publish_skill.py authored-skills/<name>
```

That script:

- refuses to run without `SKILL.md` frontmatter
- copies the skill into `authored-skills/`
- commits and pushes this repo
- runs `hermes skills publish <path> --to github`
- runs `hermes skills publish <path> --to clawhub`

`--dry-run` prints the commands and writes nothing.

`.env` is gitignored. If a token is ever pasted into chat, rotate it.

## Tests

```bash
python -m unittest tests/test_router.py -v
```

No network. No Hermes process.

## Config

Set in the repo `.env` or in `$HERMES_HOME/.env`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BAE_MAX_SKILLS` | `5` | Max skills listed in the injection |
| `BAE_MIN_SCORE` | `2.5` | Minimum lexical score to mention a skill |
| `GITHUB_TOKEN` | unset | Publish only |
| `GITHUB_USERNAME` | unset | Publish only |
| `GITHUB_REPO` | `before-anything-else` | Publish only |

## Slash command

`/bae` — last routing decision (matches, gap, catalog size).

## Limits

- Does not change Hermes’s system prompt (that would bust the prompt cache)
- Does not spawn a second agent mid-hook
- Does not guarantee the model obeys the injection
- Does not replace judgment on whether a new skill should exist
- Does not read or upload `.env`

## License

MIT. See `LICENSE`.

Authored by Chad Keith.
