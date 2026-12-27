package org.commanderlab.xmage;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;

public final class Main {

    /**
     * The name of the older Protocol-2 JSONL lane ({@link JsonlBridge}). Some of its seats answer
     * with defaults, so it starts only when a caller asks for it by this name.
     */
    static final String LEGACY_LANE = "legacy-jsonl";

    private Main() {
    }

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");

        /*
         * Fail before accepting requests if the real XMage dependency
         * cannot actually be loaded.
         */
        XmageProvider.verifyRuntimeLoaded();

        if (args.length == 3 && "phase6".equals(args[0])) {
            Phase6DifferentialAdapter.run(Path.of(args[1]), Path.of(args[2]));
            return;
        }
        if (args.length == 2 && "full-game-replay".equals(args[0])) {
            // #662: clean-process replay of a full-game replay export.
            System.exit(XmageFullGameReplayVerifier.run(Path.of(args[1]), System.out));
            return;
        }
        if (args.length == 2) {
            // Backward-compatible B4-F file-mode form introduced before the explicit subcommand.
            Phase6DifferentialAdapter.run(Path.of(args[0]), Path.of(args[1]));
            return;
        }
        if (args.length == 1 && "full-game".equals(args[0])) {
            runFullGameJsonl();
            return;
        }
        if (args.length == 1 && "midgame".equals(args[0])) {
            runMidgameJsonl();
            return;
        }
        if (args.length == 1 && LEGACY_LANE.equals(args[0])) {
            runCompatibilityJsonl();
            return;
        }

        // No lane named, or an unknown one: nothing starts (R7-bridge-16).
        System.err.println("BRIDGE_LANE_REQUIRED: name the lane to start, one of: full-game, "
                + "midgame, " + LEGACY_LANE + ", full-game-replay <export>, "
                + "phase6 <input> <output>.");
        System.exit(2);
    }

    private static void runCompatibilityJsonl() throws Exception {
        JsonlBridge bridge = new JsonlBridge();
        try (
                BufferedReader input = stdin();
                PrintWriter output = stdout()
        ) {
            String line;
            while ((line = input.readLine()) != null) {
                if (line.isBlank()) {
                    continue;
                }
                JsonlBridge.Result result = bridge.handle(line);
                output.println(result.json());
                output.flush();
                if (result.shutdown()) {
                    break;
                }
            }
        }
    }

    private static void runFullGameJsonl() throws Exception {
        XmageFullGameJsonlBridge bridge = new XmageFullGameJsonlBridge();
        try (
                BufferedReader input = stdin();
                PrintWriter output = stdout()
        ) {
            String line;
            while ((line = input.readLine()) != null) {
                if (line.isBlank()) {
                    continue;
                }
                XmageFullGameJsonlBridge.Result result = bridge.handle(line);
                output.println(result.json());
                output.flush();
                if (result.shutdown()) {
                    break;
                }
            }
        }
    }

    private static void runMidgameJsonl() throws Exception {
        XmageMidgameJsonlBridge bridge = new XmageMidgameJsonlBridge();
        try (
                BufferedReader input = stdin();
                PrintWriter output = stdout()
        ) {
            String line;
            while ((line = input.readLine()) != null) {
                if (line.isBlank()) {
                    continue;
                }
                XmageMidgameJsonlBridge.Result result = bridge.handle(line);
                output.println(result.json());
                output.flush();
                if (result.shutdown()) {
                    break;
                }
            }
        }
    }

    private static BufferedReader stdin() {
        return new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8)
        );
    }

    private static PrintWriter stdout() {
        return new PrintWriter(System.out, true, StandardCharsets.UTF_8);
    }
}
