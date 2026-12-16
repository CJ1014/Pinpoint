# Halfspace project inventory

*Living document. Last checked 2026-12-16.*

**Sources:**
- GitHub repository metadata;
- read-only shallow clones of the repositories CJ selected (README, status docs, licence, file layout, latest commit). Nothing was written to any of those repositories.

The earlier round-based inventory (`HALFSPACE_UNIFICATION_ROUND4.md`) is kept as history.

**Access granted (read-only):** Hyperspatial, Stellar-Engineering, streetbound, Wildlines, SOVEREIGN. EverFest is public, so it was read without attaching anything. Command Center already has write access for the board pull request.

## Selected projects

| Project | Repository | What it is | State (from its own docs) | Tech | Licence | Relation to PinPoint |
|---|---|---|---|---|---|---|
| **PinPoint** | `CJ1014/Pinpoint` (public) | Halfspace's AI assistant and intelligence kernel; home of Sentinel, Phoenix and Evolution | continuous development; kernel v2.2 accepted by the independent evaluator | Python | MIT | — |
| **Halfspace Command Center** | `CJ1014/Halfspace-Command-Center` (private) | private business management (inquiries, clients, payments) for the owner and a guardian | M1 foundation, test data only; development board in review (PR #4) | Cloudflare Worker + D1, JS | none | the board shows PinPoint, Sentinel, Phoenix and Evolution work; PinPoint has no access to the app |
| **Hyperspatial** (Engine, Studio, **Hypermotion**) | `CJ1014/Hyperspatial` (private) | open-source 4D creative ecosystem: Engine (4D tech), Studio (editor), **Hypermotion (4D animation medium)** | M0 4D maths core complete, in review; M1+ not started | Rust (+ design system, Python tools) | **Apache-2.0** (NOTICE: "CJ and the Hyperspatial contributors") | none yet |
| **Stellar Engineering** | `CJ1014/Stellar-Engineering` (private) | Minecraft 1.21.1 NeoForge mod: industry → stellar megastructures → catastrophe | `0.1.0-alpha`, M0 Foundation complete | Java (NeoForge) | **none** | none |
| **EverFest** | `CJ1014/Everfest` (**public**) | Minecraft 1.21.1 NeoForge mod: a living holiday calendar for villages | **1.0.0 released** (2026-10-31) | Java (NeoForge), 600 files | **none, although the repository is public** | none |
| **Streetbound** | `CJ1014/streetbound` (private) | unknown | **empty placeholder**: one README containing only its title (2026-12-02) | — | none | none |
| **WILDLINES** | `CJ1014/Wildlines` (private) | open-world off-road riding sandbox (Ride, Build, Customize, Explore) | **already on continuous development** with a living roadmap; playable riding prototype | Unreal Engine 5.9, C++ | none | none |
| **SOVEREIGN** | `CJ1014/SOVEREIGN` (private) | Minecraft 1.21.1 modpack + SOVEREIGN mod: build a nation, shape history | living status; mod v0.2.0 deployed on a localhost server; "no milestone past M0 without CJ's approval" | Java (NeoForge), pinned mod manifest | none for own code; depends on **Kiloton** (third-party, All Rights Reserved, not committed: good) | none |
| **ELSEWHERE** | **not found** | — | no repository, no mention in any repository checked | — | — | — |

## Things worth CJ's attention (observations only; nothing was changed)

1. **EverFest is public with no licence file.** Without one, others have no legal permission to reuse it. That may be intended, but an explicit licence, or "All Rights Reserved" in the README, removes doubt. Choosing a licence is CJ's call (with a guardian for anything legal).
2. **Three projects still use milestone gates** (Hyperspatial, Stellar Engineering, SOVEREIGN). WILDLINES has already moved to continuous development. Whether the continuous-development directive applies to them is CJ's decision, so their documents were not edited.
3. **SOVEREIGN's status doc is stale on one item:** it still asks CJ to create `CJ1014/SOVEREIGN`, which now exists.
4. **Streetbound** has no content yet.
5. **No committed secrets were found.** All seven repositories were scanned for common key and token patterns (Anthropic, Stripe live, GitHub, AWS, private keys), with no hits.
6. **Hypermotion exists**, as part of Hyperspatial (135 mentions there). It is not a separate repository, so nothing is missing.

## Halfspace projects missing from the requested list

**Repositories that exist but were not on the list.** Metadata only; they were not read because they weren't selected.

| Repository | Visibility | Last push | Note |
|---|---|---|---|
| `Halfspace-Website` | private | 2026-12-07 | the studio's public site; Command Center's README refers to "the public website" |
| `THRESHOLD` | private | 2026-11-22 | unknown |
| `OddFrame-Production` | private | 2026-11-17 | unknown |
| `Mc-Baseball` | public | 2026-10-03 | unknown |
| `Way-Through` | public | 2026-09-27 | unknown |
| `BikeHub` | private | 2026-09-09 | unknown |
| `Video-Editor` | private | 2026-05-31 | unknown |
| `MacOS` | public | 2026-05-29 | unknown |
| `CardSurge` | public | 2026-04-23 | unknown |
| `AllCreateStufAndThings` | public | 2025-08-26 | probably an archive |
| `shadowline-terminal`, `shadowline-terminal-1` | public | 2025-04-21 | probably a duplicate pair |

**Names CJ mentioned before that have no repository anywhere:**
- ELSEWHERE, Alexandria, Soma, Oneiric, Synapse.
- Lifeline. *Phoenix* is PinPoint's recovery protocol, so "Phoenix + Lifeline" may refer to it, or may be something separate; CJ to clarify.

Per instructions, no replacement repositories were created.

## Next for the inventory
- CJ confirms which of the unlisted repositories are Halfspace projects; then read-only access to those, if wanted.
- Where ELSEWHERE and the other unlocated projects live, if they exist outside GitHub (for example a local folder or a design doc).
