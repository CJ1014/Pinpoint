# Shared Minecraft technology: research and recommendation

*Research and recommendations only, as approved. No project was changed and no dependency migration was made. Facts were read from each repository's `gradle.properties`, `build.gradle` and source on 2026-12-17.*

## What the projects actually run on

| | Stellar Engineering | EverFest | SOVEREIGN mod | MC Baseball |
|---|---|---|---|---|
| Minecraft | 1.21.1 | 1.21.1 | 1.21.1 | **1.20.1** |
| Loader | NeoForge 21.1.267 | NeoForge 21.1.265 | NeoForge 21.1.265 | **Forge 47.4.26** |
| Build plugin | ModDevGradle 2.0.148 | ModDevGradle 2.0.148 | ModDevGradle 2.0.150 | **ForgeGradle 6** |
| Java | 21 | 21 | 21 | **17** |
| Mappings | Parchment 2024.11.17 | Parchment 2024.11.17 | Parchment 2024.11.17 | official |
| Size (main Java files) | 59 | 193 | 34 | 190 |
| Unit tests / GameTest classes | 9 / 2 | 11 / 14 | 4 / 0 | 21 / 3 |
| Config (`ModConfigSpec`) | yes (settings service, validated, audited) | yes | yes | yes (`ForgeConfigSpec`) |
| Client networking | 5 classes (validated payloads) | 13 classes | **none** (server-side) | SimpleChannel (protocol v5) |
| Persistence | versioned `SavedData` with migrator | `SavedData` / attachments | **SQLite** with migrations + audit log | `SavedData` |
| Commands | yes | yes | yes | yes |
| External network | none | none | none | **MLB Stats API** (server only, async) |

**Conclusion from the facts:**
- Three projects share an identical platform: 1.21.1, NeoForge 21.1.26x, MDG 2.0.x, Java 21, the same Parchment.
- **MC Baseball is on a different platform and Java version.** Sharing runtime code with it would mean porting it first, which is a large decision.
- Even the three compatible projects differ internally. SOVEREIGN is server-only with SQLite; EverFest leans heavily on networking; Stellar Engineering has a strict settings/permission model.

## Options compared

| Option | Benefit | Cost and risk | Fit |
|---|---|---|---|
| **A. Shared runtime library** (a common mod or jar every project depends on) | one implementation of config, networking and persistence helpers | **Version coupling:** every project must move NeoForge versions together. One bug affects all. Release coordination for a one-person studio. The jar has to be shipped alongside each mod. The projects' internals differ enough that the common surface is small. | **Not recommended now.** The maintenance cost outweighs the benefit at this size. |
| **B. Reusable project template** (build files, CI workflow, GameTest harness, folder layout, docs skeleton) | new mods start correct; CI and test conventions stay consistent | low: a template is copied once, then each project owns its copy | **Recommended** for the build/test/CI layer |
| **C. Selectively extracted components, copied in** (small, pure-Java, well-tested pieces, vendored with a source note and version) | reuse proven code without a runtime dependency | low to moderate: copies can drift, which a header comment and an occasional diff keep in check | **Recommended** for 2–3 specific pieces (below) |
| **D. Fully independent implementations** | no coupling at all | duplicated effort on infrastructure problems | **The default** for anything not listed under B or C |

## Recommendation

1. **Template (option B), from Stellar Engineering's setup**, which is the most recent and best tested:
   - MDG `build.gradle` with pinned versions and Parchment;
   - run configurations including `gameTestServer`;
   - a GitHub Actions build-and-test workflow;
   - the client smoke-test pattern;
   - the continuous-development docs skeleton (BACKLOG with the standard sections).

   Applied only to **new** projects, or when a project chooses to adopt it.
2. **Copy-in components (option C)**, with candidates chosen because they are pure logic, already tested and useful in more than one project:

| Component | From | Useful to |
|---|---|---|
| Versioned world-state + migrator (lenient load, keeps unknown and newer data, refuses downgrade) | Stellar Engineering | EverFest; future mods |
| Settings service pattern (permission → rate limit → revision → validation → apply → audit → broadcast) | Stellar Engineering | SOVEREIGN (nation admin settings), EverFest (holiday config) |
| Async external-data client (timeouts, backoff, coalescing, never blocks the server thread) | MC Baseball Live Mode (`LiveApiClient`) | SOVEREIGN's planned authenticated website API, if one is built. Needs porting to 1.21.1 first: pure Java, so feasible. |
| SQLite migrations + append-only audit log | SOVEREIGN | any server-side mod that needs real records |

3. **Version hygiene (cheap):** keep the three NeoForge projects on the same NeoForge 21.1.x patch line, so a template or copied component works unchanged. They are 21.1.265–267 now; aligning is a small, per-project change for each project's own backlog.
4. **Leave independent:**
   - client networking: too different per game;
   - gameplay systems;
   - SOVEREIGN's modpack manifest tooling;
   - MC Baseball as a whole, unless CJ decides to port it.

## Status

- **Template built:** `studio/minecraft/neoforge-1.21.1-template/` (NeoForge 21.1.267, ModDevGradle, Java 21). It has a `/examplemod status` command, a GameTest harness with one empty-structure test, CI (build + GameTests), a backlog skeleton, and the world-state migrator as the first copy-in component (with its unit test). Verified in the cloud container: `./gradlew build` and `./gradlew runGameTestServer` pass (1 of 1 GameTest). Not yet tested on Windows.
- **MC Baseball stays on Forge 1.20.1** (CJ, standing-authority message). Revisit once its Live Mode work is finished.

## Areas the directive asked about, one line each

| Area | Verdict |
|---|---|
| Configuration | pattern (Stellar's settings service) via copy-in |
| Networking and sync | keep independent; share only "validate every payload" as a written rule |
| Persistent data | copy-in: versioned migrator (`SavedData`) or SQLite + audit (server-side records) |
| Admin utilities | commands stay per project; a shared `/<mod> status` convention in the template |
| Dev and test infrastructure | template (MDG, GameTests, client smoke test, CI) |
| Diagnostics and logging | template convention: one `LogUtils` logger per mod, one log line per outage, a debug-recording switch (MC Baseball's pattern) |
| Performance monitoring | spark is used in SOVEREIGN; document a profiling checklist in the template; no shared code |
| Common interfaces and utilities | only the copy-in components above |
| Build and distribution | template: versioned jar naming, CHANGELOG, licence field; distribution platforms per project |
