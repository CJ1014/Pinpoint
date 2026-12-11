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
exists. To make that permanent, CJ can add a tag. No tag has been pushed yet,
because pushing anything other than the working branch needs his permission:

```bash
git tag -a archive/main-2026-05-09 ea77d96a559762384a1a3aaea50470833f6634ee \
    -m "Legacy main (Groq/Gemini chat app + PWA), archived by Halfspace Round 1"
git push origin archive/main-2026-05-09
```

To look at it or run it:

```bash
git switch --detach ea77d96a559762384a1a3aaea50470833f6634ee   # read-only look
git switch claude/self-thinking-ai-Y1dqA                       # come back
```

## Rules

- Do not delete `main` or force-push to it.
- Do not merge the active branch into `main` until CJ decides what `main` should
  become (Round 2 decision D7).
