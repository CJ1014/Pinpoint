# Read-only synchronisation of development activity (research)

**Goal.** Keep the development board current from what actually happens in the project repositories (commits, pull requests, CI results), without giving any automation or AI access to Command Center's business data, Stripe, authentication or admin controls.

**Status:** option C exists as a **local prototype** (`activity_digest/`, tests in `tests/test_activity_digest.py`). It reads synthetic fixtures, or existing local clones with `git log` on the checked-out branch, and writes `proposals.json` + `digest.md` for a person to review. It has no network code, no credentials, no access to Command Center and no scheduling. Nothing is deployed.

```
python -m activity_digest --fixtures activity_digest/fixtures/synthetic.json --out digest_out
python -m activity_digest --local-repo hyperspatial=../hyperspatial --since "14 days ago" --out digest_out
```

## Constraints (from CJ's directive and Command Center's security model)

1. No agent gets direct access to the existing business application.
2. AI integration stays isolated from client information, financial records, Stripe, authentication infrastructure and admin controls.
3. Repository access is **read-only**.
4. **People decide what goes on the board.** A sync may *propose*, never write.

## Options considered

| Option | How | Verdict |
|---|---|---|
| A. Command Center pulls from GitHub | a scheduled Worker in the business app calls the GitHub API with a token | **Rejected.** It puts a GitHub token and an outbound integration inside the business app, widens its attack surface, and mixes development automation with client and payment data. |
| B. Agents write to the board API | give PinPoint or another agent an account or token for Command Center | **Rejected.** Explicitly not allowed; Command Center's identity model is two people only. |
| C. A separate, read-only "activity digest" outside Command Center | a small job, in its own repository or in PinPoint's tools, reads GitHub with a **read-only, fine-grained token** limited to the approved repositories. It writes a static digest (JSON + Markdown) to its own place. Command Center **never calls it**. A person opens the digest and copies or accepts items into the board. | **Recommended first step.** No new access to the business app. Easy to audit. Easy to switch off. |
| D. Like C, plus a one-click "import proposal" in the board | the digest is signed. The board shows "proposed updates" read from a URL the owner configures; each needs an explicit click by a signed-in person, and the import is validated like any other write. | Possible later. It needs a review of how the board fetches the digest (fixed URL, signature check, size limits) and CJ's approval. |

## What the digest would contain (option C)

Per repository, since the last run:
- merged and open pull requests (title, number, link, state, CI conclusion);
- CI results on the default branch (pass/fail, workflow, link);
- commits on the default branch (short hash, first line, link);
- changes to each project's backlog file, as "backlog changed" plus a link. The digest doesn't interpret the backlog.

**Mapping to the board's evidence strengths:**
- a commit or PR is *reported* evidence;
- a passing CI run is *tested* evidence;
- an independent evaluator scorecard, or CJ's sign-off, is *verified*.

The digest never upgrades a strength by itself.

**What it would never contain:** secrets, issue bodies or code. It also never covers anything from the website or Command Center beyond public CI status.

## Security notes

- **Token:** a GitHub fine-grained personal access token, read-only (`contents:read`, `metadata:read`, `pull_requests:read`, `actions:read`), limited to the approved repositories, with a short expiry. It sits in its own runner's secret store, never in a repository or a chat. CJ creates it and can revoke it (Sentinel's credential register).
- **Where it runs:** CJ's choice: a GitHub Actions workflow in a separate private repository, or a manual command on the laptop. Not inside Command Center.
- **Prompt injection.** If an AI later summarises the digest, commit messages and PR titles are untrusted text. The summary is data for a person to read; nothing in it triggers actions.
- **Failure mode:** if the digest is stale or missing, the board is simply less current. Nothing breaks.

## Next steps (when CJ wants them)

1. Approve option C and choose where it runs.
2. CJ creates the read-only token.
3. Build the digest job, with tests on recorded API responses and no live calls in CI.
4. Later, review option D separately.
