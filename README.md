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

A Hermes **plugin** that runs on **every user turn**, before the model picks tools.

It reads the prompt, scores it against every installed skill and user-facing plugin, and injects a short mandatory brief:

- load these skills with `skill_view` *now*
- or, if nothing good exists / the last reply was below bar, author a better skill, retry, and compare

It is **not** a Hermes inbound webhook. Those start a brand-new agent run when GitHub/Stripe/CI POST in. They cannot intercept the chat you are already having. The thing that actually fires first on every turn is `pre_llm_call`.

## Why a plugin and not a skill

Skills only run if the model bothers to load them. You asked for something that fires whether the model feels like it or not. Hermes official skill rules also reject “router / hub” skills. A plugin hook is the supported primitive.

```
you type
   │
   ▼
pre_llm_call  ← this plugin (automatic)
   │  injects a BEFORE-ANYTHING-ELSE block into the user message
   ▼
model starts the tool loop  (system prompt unchanged, cache stays intact)
   │
   ▼
post_llm_call  ← quality sniff
   │  if the reply looks like a plan instead of work, arm a retry for next turn
   ▼
done
```

`post_llm_call` **cannot rewrite the same turn**. Hermes ignores its return value. A second `hermes chat` spawned from the hook would recurse and burn money. So a below-bar reply writes `pending_retry.json`; the *next* turn injects the author/retry/compare procedure.

## What you need

- Hermes Agent already installed (`hermes` on PATH)
- Python 3.11+ (Hermes brings this)
- Windows, macOS, or Linux
- Optional later: a GitHub token, for publishing

## Install on this machine (already done if I set it up)

Workspace:

```text
C:\Users\chadp\before-anything-else
```

That folder is junctioned to:

```text
%LOCALAPPDATA%\hermes\plugins\before-anything-else
```

Enable it (one time):

```bash
hermes plugins enable before-anything-else
```

Confirm:

```bash
hermes plugins list
hermes plugins doctor before-anything-else
```

**Restart Hermes** (quit this CLI session and open a new one). Plugins load at process start. The current chat will not pick it up mid-session.

Then type anything. If it is a real task, the model should `skill_view` matched skills before other tools. Check the last decision in-session:

```text
/bae
```

Logs live at:

```text
%LOCALAPPDATA%\hermes\before-anything-else\decisions.jsonl
```

## Fresh install on another machine

```bash
git clone https://github.com/chchchadzilla/before-anything-else.git
# Windows junction (run from an elevated-enough shell if needed):
#   mklink /J "%LOCALAPPDATA%\hermes\plugins\before-anything-else" "C:\path\to\before-anything-else"
# macOS / Linux:
#   ln -s /path/to/before-anything-else ~/.hermes/plugins/before-anything-else

hermes plugins enable before-anything-else
# restart hermes
```

After the GitHub repo exists you can also:

```bash
hermes plugins install chchchadzilla/before-anything-else --enable
```

(`hermes plugins install` wants a git URL / owner/repo, not a random local folder.)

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
├── scripts/publish_skill.py            # GitHub + hermes skills publish
├── tests/test_router.py
├── assets/banner.png
├── .env.example                        # copy to .env — never commit .env
├── .gitignore
├── LICENSE                             # MIT
└── README.md
```

## Matcher (what “checks all the skills” actually means)

On every turn the hook walks:

- `$HERMES_HOME/skills/**/SKILL.md`
- this repo’s `skills/` and `authored-skills/`
- bundled `hermes-agent/skills` and `optional-skills` if that checkout exists
- user-facing `plugin.yaml` files (skips platform/image/video/memory backends)

It tokenizes your prompt, scores name / description / tags, and keeps the top hits above `BAE_MIN_SCORE` (default `2.5`), capped at `BAE_MAX_SKILLS` (default `5`).

It does **not** call an LLM inside the hook. An extra model call on every message would add latency, cost, and a re-entry risk. The official skill index is already in the system prompt; this hook’s job is to *force the load*, not re-discover the universe.

Greetings and slash commands are logged but inject nothing, so “hey” does not burn tokens.

A task with no decent match sets `GAP`. A match whose description is a stub can also set `GAP` (“meh, write a better one”).

## Quality retry

`quality.py` flags replies that look like:

- an action request answered with “I would / you could / here’s a plan”
- an action request with a tiny final answer
- a “write a skill” request with no fenced content

If flagged, the next user message gets a `QUALITY RETRY` block. The bundled procedure skill (`plugin:before-anything-else`) says: author with `skill_manage`, copy into `authored-skills/`, redo the task, compare, then publish if a token exists.

## GitHub + Hermes publish

1. Create the empty repo `chchchadzilla/before-anything-else` on GitHub (no README, or you’ll rebase).
2. In this folder, copy `.env.example` to `.env` and put:

```env
GITHUB_TOKEN=ghp_or_fine_grained_token_here
GITHUB_USERNAME=chchchadzilla
GITHUB_REPO=before-anything-else
```

Token scopes: `repo` (classic) or Contents + Metadata on that repo (fine-grained).

3. First push of *this* plugin:

```bash
cd C:\Users\chadp\before-anything-else
git remote add origin https://github.com/chchchadzilla/before-anything-else.git
git push -u origin HEAD
```

Or, if you prefer SSH: `git@github.com:chchchadzilla/before-anything-else.git`.

4. Later, when the retry loop authors a new skill:

```bash
python scripts/publish_skill.py authored-skills/<name>
```

That script:

- refuses to run without `SKILL.md` frontmatter
- copies the skill into `authored-skills/`
- commits and pushes this repo (so GitHub has it)
- runs `hermes skills publish <path> --to github`
- runs `hermes skills publish <path> --to clawhub`

`--dry-run` prints the commands and writes nothing.

`.env` is gitignored. If you ever paste a token into chat, rotate it.

## Tests

```bash
python -m unittest tests/test_router.py -v
```

No network. No Hermes process.

## Config knobs

Set in this repo’s `.env` or in `%LOCALAPPDATA%\hermes\.env`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BAE_MAX_SKILLS` | `5` | Max skills listed in the injection |
| `BAE_MIN_SCORE` | `2.5` | Minimum lexical score to mention a skill |
| `GITHUB_TOKEN` | unset | Publish only |
| `GITHUB_USERNAME` | `chchchadzilla` | Publish only |
| `GITHUB_REPO` | `before-anything-else` | Publish only |

## Slash command

`/bae` — last routing decision (matches, gap, catalog size).

## What this will not do

- Change Hermes’s system prompt (that would bust the prompt cache)
- Auto-spawn a second agent mid-hook
- Guarantee the model obeys the injection (it usually does; it is still a model)
- Replace your judgment on whether a new skill should exist
- Read or upload `.env`

## Banner

`assets/banner.png` was generated through the image backend attached to this Hermes session (FAL FLUX). Swap the file anytime; the README points at that path.

## License

MIT. See `LICENSE`.
