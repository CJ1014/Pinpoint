# Halfspace NeoForge 1.21.1 mod template

Starting point for new Halfspace Minecraft mods on **Minecraft 1.21.1 · NeoForge 21.1.267 · ModDevGradle 2.0.148 · Java 21 · Parchment 2024.11.17**, taken from Stellar Engineering's tested setup. Adopting it is optional per project. Copy it; don't depend on it.

## Use
1. Copy this folder into the new repository.
2. Rename `examplemod` (in `gradle.properties`, `settings.gradle`, the package and `MOD_ID`) and the group id.
3. `./gradlew build` (compiles + unit tests); `./gradlew runGameTestServer` (GameTests); `./gradlew runClient`.
4. Replace this README; add `BACKLOG.md` from `BACKLOG.template.md`.

## Included
- `build.gradle`: client, server, gameTestServer and data runs; unit tests inside a bootstrapped NeoForge; mod metadata generated from `gradle.properties`.
- `.github/workflows/build.yml`: build, unit tests and GameTests on every push and PR.
- A starter mod (`ExampleMod`) showing the conventions: one logger, a `/<modid> status` command, a GameTest.
- **Copy-in component `world-state-migrator` v1** (from Stellar Engineering, with its tests): versioned NBT world state, one migration step at a time; newer data loaded leniently and preserved.

## Conventions
- **Logging:** one `LogUtils.getLogger()` per mod; one log line per outage, not one per retry.
- **Server authority:** clients send requests; the server validates permission, ranges and revisions.
- **Persistence:** every saved format carries `schema_version`; never edit a released migration, add a new one.
- **Diagnostics:** a debug-recording switch (off by default, capped), as in MC Baseball's Live Mode.
- **Releases:** versioned jar name, `CHANGELOG.md`, licence set in `gradle.properties` (`mod_license`).
- **Docs:** continuous development; a `BACKLOG.md` with objectives, active work, defects, debt, upcoming features, dependencies, testing, decisions.
