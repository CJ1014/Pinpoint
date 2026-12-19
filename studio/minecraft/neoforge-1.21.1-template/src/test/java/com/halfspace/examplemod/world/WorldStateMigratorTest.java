// Copy-in component "world-state-migrator" v1, from Stellar Engineering @ c909055 (Halfspace).
// Copied, not shared: rename the package when adopting; record the source version in the project's notes.
package com.halfspace.examplemod.world;

import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class WorldStateMigratorTest {

    private static WorldStateMigrator.Migration step(int from, String key) {
        return new WorldStateMigrator.Migration() {
            @Override
            public int fromVersion() {
                return from;
            }

            @Override
            public CompoundTag apply(CompoundTag tag) {
                tag.putBoolean(key, true);
                return tag;
            }
        };
    }

    @Test
    void appliesStepsInOrderAndStampsVersion() {
        WorldStateMigrator migrator = new WorldStateMigrator(List.of(step(2, "b"), step(1, "a")));
        CompoundTag input = new CompoundTag();
        input.putInt("schema_version", 1);
        WorldStateMigrator.Result result = migrator.migrate(input, 3);
        assertEquals(3, result.resultVersion());
        assertEquals(3, result.tag().getInt("schema_version"));
        assertTrue(result.tag().getBoolean("a") && result.tag().getBoolean("b"));
        assertEquals(List.of("v1->v2", "v2->v3"), result.appliedSteps());
        assertFalse(input.contains("a"), "input must not be mutated");
    }

    @Test
    void currentVersionIsUntouched() {
        CompoundTag input = new CompoundTag();
        input.putInt("schema_version", 1);
        WorldStateMigrator.Result result = WorldStateMigrator.DEFAULT.migrate(input, 1);
        assertTrue(result.appliedSteps().isEmpty());
        assertEquals(input, result.tag());
    }

    @Test
    void missingStepIsReportedNotThrown() {
        CompoundTag input = new CompoundTag(); // no version => 0
        WorldStateMigrator.Result result = WorldStateMigrator.DEFAULT.migrate(input, 1);
        assertEquals(0, result.originalVersion());
        assertEquals(1, result.appliedSteps().size());
    }

    @Test
    void newerDataIsDetected() {
        CompoundTag input = new CompoundTag();
        input.putInt("schema_version", 9);
        assertTrue(WorldStateMigrator.DEFAULT.migrate(input, 1).newerThanSupported(1));
    }

    @Test
    void duplicateStepsRejected() {
        assertThrows(IllegalArgumentException.class, () -> new WorldStateMigrator(List.of(step(1, "a"), step(1, "b"))));
    }
}
