# D8 — cloud privacy report

| Status | |
|---|---|
| Implemented | commit `0bf8f26` (`pinpoint/privacy/egress.py`, `agent.py`, `tools.py`, `pinpoint/security/audit.py`, `scripts/pinpoint_egress.py`) |
| Tested | 14 tests in `tests/test_egress.py` (cloud container) |
| Validated on target hardware | **no** |

## What leaves the machine

| Path | Destination | Covered |
|---|---|---|
| Claude chat (`agent.chat_completion`, Anthropic client) | Anthropic API | **yes**: message filter and httpx request hook |
| OpenAI-compatible chat when the endpoint is not local | that provider | **yes**: filter and hook |
| `deep_think` | provider | **yes**: hook through `http_client=egress.http_client` |
| Local Ollama (127.0.0.1) | nowhere | not filtered (nothing leaves) |
| `search_web`, `fetch_url` | search engines and websites | **not covered**: queries leave as typed |
| Text-to-speech or other third-party APIs, if configured | provider | not covered |

## Controls

1. **Message filter** (`filter_messages`):
   - redacts credentials, by pattern and by the literal values of secret-named environment
     variables
   - redacts email addresses and phone numbers
   - replaces the home path with `~` and the Windows username with `<user>`
   - withholds images, including Ollama-style `images` fields
2. **Request hook** (`_request_hook` on an httpx client): every non-local request is logged.
   It is **blocked** (`EgressBlocked`) if the body still contains a secret value or image data.
   This is the backstop for call paths that skip step 1.
3. **Visibility:**
   - each cloud request writes one line to `output/egress/egress-<day>.jsonl` (destination,
     size, hash, what was redacted)
   - `PINPOINT_EGRESS_LOG_FULL=1` also stores the redacted text, locally
   - `python scripts/pinpoint_egress.py` shows the log
4. **Audit log redaction:** literal secret values are now also removed from the local audit log.
5. **Knowledge file:** `pinpoint_knowledge.txt` no longer contains `C:\Users\cjand…` paths.

## Age-related safety context — deliberately kept

`main.py` and `pinpoint_knowledge.txt` tell the model that CJ is 13. **This is kept.** It is an
age-appropriateness safety control. The Round 2 response says: "Do not remove locally enforced
age-appropriate protections or other necessary safeguards. Privacy minimization must not become
a mechanism for bypassing service eligibility requirements or safety controls."
`egress.py` documents this and does not strip it.

**Service eligibility (decision for CJ and his guardian, not for the assistant):** the
consumer and API terms of some AI providers set minimum ages, some at 18. Whether, and how, CJ
uses a cloud provider is for CJ and a parent or guardian to check against each provider's
current terms. PinPoint works fully with local models only, so cloud use is optional. Nothing in
this round hides CJ's age from a provider.

## Residual risks

- Names and other free-text personal details are not redacted (only emails, phones, paths and
  secrets).
- Web search queries leave unfiltered.
- The pattern list can miss new credential formats.
- The two API keys that were pasted into an earlier conversation must be **revoked by CJ** at
  the provider consoles. Redaction does not fix an exposed key.
