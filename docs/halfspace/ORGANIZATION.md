# Halfspace organisational model

*Living document; a proposal. Nothing has been reorganised: no repository moved, renamed, transferred or re-licensed, and no organisation-wide automation was deployed.*

## Authority

```
                              CJ: founder, studio head, final authority
                                              │
        PinPoint: central operational intelligence (planned role; today: an assistant
        plus a shadow-only kernel). Coordinates authorised work, keeps the backlog
        and board current, prepares decisions for CJ. Acts only within what CJ has
        authorised.
                                              │
 ┌──────────────┬───────────────┬─────────────┴──┬───────────────┬──────────────┬──────────────┐
 AI & research   Software &      Game            Creative        Experimental   Business
                 infrastructure  development     production      technology     operations

 Independent of PinPoint, reporting to CJ directly:
   Sentinel (containment and termination)
   Phoenix (recovery)
   Evolution's evaluator (judging improvements)
```

**Why the three safety and assurance systems sit outside PinPoint's line.** PinPoint must never control the mechanisms that contain it, recover it or judge it. Organisationally, they answer to CJ. Technically, PinPoint has no write access to their code, configuration or keys:
- Sentinel runs under a separate account;
- Phoenix's vault key is kept offline;
- the evaluator lives in a repository only CJ can write to.

## Divisions and projects

Each project is classified by what its repository actually contains, not by its name.

| Division | Projects | What they actually are |
|---|---|---|
| **AI & research** | PinPoint | AI assistant and cognitive kernel (Python), research harness |
| | Sentinel · Phoenix · Evolution | emergency containment · offline recovery · gated self-improvement with independent evaluation. They live in the PinPoint repository but are governed independently (see above). |
| **Software & infrastructure** | Studio-wide tooling | the development board, the continuous-development process, shared CI practice |
| **Game development** | WILDLINES | open-world off-road riding sandbox (Unreal Engine 5.9, C++) |
| | THRESHOLD | first-person liminal horror and puzzle game (Unity 6, URP) |
| | SOVEREIGN | nation-building Minecraft modpack plus a custom NeoForge mod (Java) |
| | Stellar Engineering | stellar-megastructure Minecraft mod (NeoForge, Java) |
| | EverFest | holiday-calendar Minecraft mod (NeoForge, Java). **Released 1.0.0** |
| | MC Baseball | baseball game mod for Minecraft Forge 1.20.1, with live MLB data. **Active again** |
| | One Shot (repository "Way-Through") | browser first-person stickman shooter (three.js). **Archived; history preserved** |
| | All Create Stuf and Things | Fabric modpack listing (README + licence only). **Kept dormant by decision** |
| **Creative production** | OddFrame Production | coordination repository for the OddFrame Shorts video series |
| **Experimental technology** | Hyperspatial (Engine, Studio, Hypermotion) | 4D creative ecosystem in Rust; maths core done |
| **Business operations** | Halfspace Website | **live production site with live Stripe billing** |
| | Halfspace Command Center | private business management (clients, payments), plus the development board |
| **Unassigned** | Streetbound | empty placeholder repository |
| | ELSEWHERE, Alexandria, Soma, Oneiric, Synapse, Lifeline | registered concepts until their locations are confirmed |

## Boundaries that the structure must keep

1. **Business operations is a protected zone.** The website and Command Center handle clients, payments, Stripe and authentication. No AI agent, PinPoint included, gets direct access to those applications, their data or their secrets. Development help happens through pull requests that a person reviews and merges, as with the board.
2. **Safety systems are independent of PinPoint** (see "Authority").
3. **Repositories stay where they are.** Divisions are a planning view. They do not move code, accounts or ownership.

## Shared technology and collaboration opportunities

| Opportunity | Projects | Why it's real | Status |
|---|---|---|---|
| **Minecraft mod foundation**: Gradle/NeoForge setup, GameTest harness, versioned world state, server-authoritative settings and networking patterns | Stellar Engineering, SOVEREIGN, EverFest (and MC Baseball on Forge) | Three NeoForge 1.21.1 projects each solve the same infrastructure problems. Stellar Engineering already has a tested settings, persistence and networking foundation. | proposal: a shared library or template, CJ's call |
| **Continuous-development documentation pattern**: one live backlog with objectives, active work, defects, debt, dependencies, validation and decisions | all | now in PinPoint, WILDLINES and SOVEREIGN, and on branches for Hyperspatial and Stellar Engineering | in progress |
| **Independent evaluation and held-out testing** | PinPoint → Hyperspatial (maths fixtures), the game test suites | The idea that the builder isn't the only judge applies to any project with acceptance tests | pattern available |
| **Procedural art and audio** | WILDLINES (procedural art, planned procedural audio), One Shot (synthesised audio, geometry built in code), THRESHOLD (audio inventory) | similar techniques for original assets without third-party licences | worth a shared notes page |
| **Video production pipeline** | OddFrame Production ↔ the studio's game trailers and devlogs | OddFrame already runs a review workflow; trailers for games could reuse it | idea |
| **Phoenix-style backup and restore** | SOVEREIGN (world backups), Command Center (restore drill), PinPoint | three projects implement backup and restore separately | idea: one recovery checklist |
| **Licensing hygiene** | EverFest (public, no licence), Stellar Engineering (none chosen), Hyperspatial (Apache-2.0), PinPoint (MIT) | studio-wide clarity on what can be reused | decision for CJ |

## How coordination works day to day (continuous model)

- Every project keeps **one live backlog**: objectives, active work, defects, debt, upcoming features, dependencies, testing and validation, decisions for CJ.
- **The board is the studio-wide view.** People update it; agents propose changes through their own repositories and progress notes.
- **Decisions reach CJ one at a time** (or in small related groups) when they're actually needed, not saved up for a checkpoint.
- **Every claimed improvement carries its evidence strength:** reported, tested or independently verified. Unfavourable results are reported alongside favourable ones.
