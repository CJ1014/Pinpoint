// Copy-in component "world-state-migrator" v1, from Stellar Engineering @ c909055 (Halfspace).
// Copied, not shared: rename the package when adopting; record the source version in the project's notes.
package com.halfspace.examplemod.world;

import net.minecraft.nbt.CompoundTag;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Upgrades saved world-state NBT from older schema versions, one version step at a time.
 *
 * <p>Rules: never modify a migration once released; add a new step instead. Steps receive a copy and must be
 * pure functions of their input. Data from a NEWER schema (world opened by an older mod build) is loaded
 * leniently and its version and unknown keys are preserved on save so a later upgrade loses nothing.
 */
public final class WorldStateMigrator {
    public static final String VERSION_KEY = "schema_version";

    /** Transforms data at {@link #fromVersion()} into {@code fromVersion() + 1}. */
    public interface Migration {
        int fromVersion();

        CompoundTag apply(CompoundTag tag);
    }

    public record Result(CompoundTag tag, int originalVersion, int resultVersion, List<String> appliedSteps) {
        public boolean newerThanSupported(int currentVersion) {
            return originalVersion > currentVersion;
        }
    }

    /** Production migrations. Empty: schema version 1 is the first released format. */
    public static final WorldStateMigrator DEFAULT = new WorldStateMigrator(List.of());

    private final Map<Integer, Migration> steps = new HashMap<>();

    public WorldStateMigrator(List<Migration> migrations) {
        for (Migration m : migrations) {
            if (steps.put(m.fromVersion(), m) != null) {
                throw new IllegalArgumentException("Duplicate migration from version " + m.fromVersion());
            }
        }
    }

    public Result migrate(CompoundTag input, int currentVersion) {
        int original = input.contains(VERSION_KEY, CompoundTag.TAG_INT) ? input.getInt(VERSION_KEY) : 0;
        CompoundTag tag = input.copy();
        int version = original;
        List<String> applied = new java.util.ArrayList<>();
        while (version < currentVersion) {
            Migration step = steps.get(version);
            if (step == null) {
                applied.add("no migration from v" + version + "; loading leniently");
                break;
            }
            tag = step.apply(tag.copy());
            applied.add("v" + version + "->v" + (version + 1));
            version++;
            tag.putInt(VERSION_KEY, version);
        }
        return new Result(tag, original, version, List.copyOf(applied));
    }
}
