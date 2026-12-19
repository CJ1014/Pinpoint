# Legacy `main` branch

**Status:** preserved and archived. Not deleted, not rewritten, not merged into.

## Exact reference

| Field | Value |
|---|---|
| Branch | `main` (local) / `origin/main` (GitHub) |
| Commit | `ea77d96a559762384a1a3aaea50470833f6634ee` |
| Subject | "Update PinPoint to GLaDOS-style personality with session framing" |
| Date | 2026-05-09 10:41:22 -0400 |
| Commits | 50 (first on 2026-05-03) |

## What it contains

A browser chat app plus PWA (`pwa/`, `intro.html`, `spec.html`) that talks to
hosted models (Groq Llama 3.3 70B, Gemini, Ollama cloud), with a GLaDOS-style
personality prompt. It also holds the early versions of `agent.py`, `tools.py`
and `main.py`, and the `*.bak_*` backups that are now in `archive/legacy_backups/`.

## How it relates to active development

`origin/main` is an **ancestor** of `claude/self-thinking-ai-Y1dqA`. This was
checked with `git merge-base --is-ancestor origin/main HEAD`, which succeeded.
All 50 of its commits are therefore already in the active branch's history.
The active branch adds roughly 350 commits on top: the v2 tool-using agent, the
v3 library, the v4 GPT-2 experiment, the Halfspace documents, and the Gate 0
security work.

Nothing on the active branch depends on `main` having any particular state.

## Recoverability

The commit stays reachable as long as **either** `main` **or** the active branch
exists. Halfspace Round 2 approved a permanent tag (decision D7).

**Round 3 status: the tag is created but not yet on GitHub.**

| | |
|---|---|
| Tag | `archive/main-2026-05-09` (annotated) |
| Points at | `ea77d96a559762384a1a3aaea50470833f6634ee` (= `origin/main`, verified 2026-12-11) |
| Existing ref with that name? | None, local or remote (checked with `git ls-remote origin 'refs/tags/archive/*'`) |
| Pushed? | **No.** The cloud session's git proxy refused the push with HTTP 403. It only allows pushes to the working branch, and policy denials are not retried. |

CJ, to finish it from your laptop (PowerShell, in the pinpoint folder):

```powershell
git fetch origin main
git rev-parse origin/main          # must print ea77d96a559762384a1a3aaea50470833f6634ee
git ls-remote origin "refs/tags/archive/*"   # must print nothing
git tag -a archive/main-2026-05-09 ea77d96a559762384a1a3aaea50470833f6634ee -m "Legacy main (Groq/Gemini chat app + PWA), archived by Halfspace Round 1; tagged in Round 3 per decision D7"
git push origin archive/main-2026-05-09
git ls-remote origin "refs/tags/archive/main-2026-05-09^{}"  # must print ea77d96...
```

No branch is deleted and no history is rewritten.

To look at it or run it:

```bash
git switch --detach ea77d96a559762384a1a3aaea50470833f6634ee   # read-only look
git switch claude/self-thinking-ai-Y1dqA                       # come back
```

## Rules

- Do not delete `main` or force-push to it.
- Do not merge the active branch into `main` until CJ decides what `main` should
  become (Round 2 decision D7).
