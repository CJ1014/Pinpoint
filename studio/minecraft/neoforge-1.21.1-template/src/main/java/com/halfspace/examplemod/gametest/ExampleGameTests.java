package com.halfspace.examplemod.gametest;

import com.halfspace.examplemod.ExampleMod;
import net.minecraft.gametest.framework.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;
import net.neoforged.neoforge.gametest.GameTestHolder;
import net.neoforged.neoforge.gametest.PrefixGameTestTemplate;

/** Example GameTest: runs with ./gradlew runGameTestServer. Replace with real in-world checks. */
@GameTestHolder(ExampleMod.MOD_ID)
@PrefixGameTestTemplate(false)
public final class ExampleGameTests {
    @GameTest(template = "empty")
    public static void serverStarts(GameTestHelper helper) {
        helper.succeed();
    }
}
