# Halfspace studio development overview

*Living document. Built from the repositories themselves (read-only), not from names. Activity dates are the latest commit on each default branch as of 2026-12-17. Companion documents: `INVENTORY.md` (records and access), `ORGANIZATION.md` (structure and boundaries).*

## At a glance

| State | Projects |
|---|---|
| **Active development** (changed within about 4 weeks; work queued) | PinPoint (with Sentinel, Phoenix, Evolution), Halfspace Command Center, WILDLINES, SOVEREIGN, Hyperspatial, Stellar Engineering, THRESHOLD, **MC Baseball (revived 2026-12-17)** |
| **Maintenance** (shipped; changes are fixes or small updates) | Halfspace Website (live, with billing), EverFest (1.0.0 released) |
| **Research** (exploratory, results not yet product) | PinPoint cognitive research; Hyperspatial's 4D engine core (also active) |
| **Dormant (kept, by decision)** | All Create Stuf and Things (since 2025-08) |
| **Archived (history preserved)** | One Shot (repository "Way-Through"): archive note added; the GitHub archive switch is waiting on CJ (settings change) |
| **Paused / waiting** (recent, but the last work waits on review) | OddFrame Production (Shorts #004–#007 in script review since 2026-11-17) |
| **Placeholder** | Streetbound (README only) |
| **Unimplemented concepts** | ELSEWHERE, Alexandria, Soma, Oneiric, Synapse, Lifeline |

Portfolio decisions (2026-12-17): One Shot archived, MC Baseball revived, All Create Stuf and Things kept dormant.

## Project by project

| Project | Purpose | Architecture | Depends on | Condition | Long-term objective (from its own docs) |
|---|---|---|---|---|---|
| **PinPoint** | Halfspace's AI assistant; planned central operational intelligence | Python; assistant + Gate 0 boundary; sandbox (namespaces + seccomp); shadow-only cognitive kernel; research harness; independent evaluator | local models (Ollama) once validated; Sentinel, Phoenix and the evaluator stay independent of it | kernel v2.2 accepted by the independent evaluator (simulated models); contradiction handling at its limit (see below); no hardware validation yet | a persistent intelligence that coordinates authorised work under CJ |
| **Sentinel** | independent emergency containment and termination | Linux mock + Windows Job-Object prototype; no PinPoint imports | a separate Windows test account | Windows run pending | dedicated controller hardware later |
| **Phoenix** | verified offline recovery into a restricted recovery mode | vault + manifest + offline key; staged restore | two encrypted USB drives (plan) | prototype + 8 synthetic incidents | real-media drills |
| **Evolution** | gated self-improvement with independent evaluation | evaluator (diff policy, sealed sets, own statistics) | CJ's private evaluation repository | 2 scorecards: one claim rejected, one accepted | a continuous candidate pipeline, always judged outside PinPoint |
| **Halfspace Command Center** | private business management + development board | Cloudflare Worker + D1 + Access; append-only audit | Cloudflare account; Stripe (read-only, planned) | foundation done; board in PR #4 | business operations for the studio |
| **Halfspace Website** | public site, contact, Stripe checkout | static site + Cloudflare Pages Functions (contact via Resend, Turnstile, Stripe Checkout, webhook) | Cloudflare, Stripe, Resend | **live production, live billing** | maintained storefront |
| **Hyperspatial** | 4D creative ecosystem (Engine, Studio, Hypermotion) | Rust workspace; property tests; CI on 3 OSes | wgpu and egui later; an MP4 encoder later | 4D maths core merged; geometry next | public open-source release |
| **WILDLINES** | open-world off-road riding sandbox | Unreal 5.9, C++ core, Blueprints for content; procedural art | UE 5.9, VS 2022, Blender (art regeneration) | playable riding prototype; continuous already | Ride / Build / Customize / Explore |
| **THRESHOLD** | first-person liminal horror and puzzle game | Unity 6 + URP, C#, assemblies + feature flags, generated scenes | Unity 6000.0.75f1 | prologue + Level 0 built; human playtests pending | full game with branching endings |
| **SOVEREIGN** | nation-building Minecraft server + custom mod | NeoForge 21.1 modpack (pinned manifest) + Java mod (SQLite, audit log) | ~16 third-party mods incl. Kiloton (All Rights Reserved) | v0.2.0 on a localhost server | public server launch |
| **Stellar Engineering** | stellar-megastructure Minecraft mod | NeoForge 1.21.1, Java; server-authoritative settings, versioned world state | NeoForge | foundation done; blocked on the energy spec | full catastrophe-and-restoration arc |
| **EverFest** | living holiday calendar for Minecraft villages | NeoForge 1.21.1, Java | optional Serene Seasons | released 1.0.0 | maintenance |
| **MC Baseball** | playable baseball in Minecraft, with live MLB following | Forge 1.20.1, Java (source recovered from the 0.7.0 jar) | Forge; a live MLB data feed | **active again**: build and all tests green (106 unit, 21 GameTests); see its `docs/ASSESSMENT.md` | Live Mode phases 5–7, presentation |
| **One Shot** (repository "Way-Through") | browser first-person stickman shooter | JavaScript, three.js (vendored), everything generated in code | none at runtime | **archived** (history preserved) | — |
| **OddFrame Production** | coordination for the OddFrame Shorts video series | Markdown plans and reviews; a Claude Code video skill | local render projects | 4 Shorts in script review | ongoing series |
| **All Create Stuf and Things** | Fabric Create-modpack listing | README + licence only | Modrinth pack (external) | dormant | — |
| **Streetbound** | unknown | none yet | — | placeholder | — |

## Shared technology: where it genuinely helps, and where it wouldn't

| Shared piece | Would help | Would not help / keep separate | Proposed form |
|---|---|---|---|
| **NeoForge mod foundation**: settings service, versioned world state, validated networking, GameTest harness | Stellar Engineering, SOVEREIGN, EverFest (same Minecraft 1.21.1 + NeoForge) | MC Baseball (Forge 1.20.1, different API) | a small shared library, or a copied template with a changelog; CJ chooses |
| **Continuous-development docs pattern** | all 14 | — | done, or on branches |
| **Independent evaluation / sealed acceptance tests** | PinPoint, Hyperspatial (maths fixtures), THRESHOLD (automated checks + human playtests) | creative projects judged by people, where taste matters more than tests | a written method, not a shared tool |
| **Procedural content techniques** (code-generated geometry, textures, synthesised audio) | WILDLINES, THRESHOLD, One Shot | — | a shared notes page; engines differ, so no shared code |
| **Backup / restore checklist** | SOVEREIGN worlds, Command Center D1, PinPoint (Phoenix) | — | one Phoenix-style checklist each project adapts |
| **Read-only activity digest** | the board, for every repository | the business apps' data (excluded) | prototype built (`activity_digest/`) |
| **Release and licensing checklist** | EverFest (public, no licence), Stellar Engineering (none chosen), THRESHOLD (company name unset) | — | one checklist; licence choices are CJ's |

**Deliberately not proposed:** one engine, one language or one repository for everything. Unreal, Unity, Rust, Java/NeoForge and the web each fit their project. Forcing a single architecture would cost more than it saves.

## What PinPoint needs to know to coordinate this (input to the cognitive research)

To be useful as the studio's operational intelligence, PinPoint must hold this map persistently:
- projects and their purposes;
- dependencies;
- who decides what;
- which systems are protected, notably the business apps;
- each project's current blockers.

It must also keep that map current from evidence (the activity digest, backlogs) and recognise when its knowledge is stale or missing. That is the long-term-context and project-awareness part of `COGNITIVE_RESEARCH.md`.
