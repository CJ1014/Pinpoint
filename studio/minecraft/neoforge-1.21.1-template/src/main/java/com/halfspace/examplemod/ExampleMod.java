package com.halfspace.examplemod;

import com.mojang.brigadier.Command;
import com.mojang.logging.LogUtils;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import org.slf4j.Logger;

/**
 * Halfspace NeoForge 1.21.1 template mod. Conventions:
 * one logger per mod; a "/<modid> status" command; data and settings validated on the server.
 */
@Mod(ExampleMod.MOD_ID)
public final class ExampleMod {
    public static final String MOD_ID = "examplemod";
    public static final Logger LOGGER = LogUtils.getLogger();

    public ExampleMod(IEventBus modBus, ModContainer container) {
        NeoForge.EVENT_BUS.addListener(ExampleMod::onRegisterCommands);
        LOGGER.info("{} loaded", MOD_ID);
    }

    private static void onRegisterCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal(MOD_ID)
                .then(Commands.literal("status").executes(ctx -> {
                    ctx.getSource().sendSuccess(() -> Component.literal(MOD_ID + ": running"), false);
                    return Command.SINGLE_SUCCESS;
                })));
    }
}
