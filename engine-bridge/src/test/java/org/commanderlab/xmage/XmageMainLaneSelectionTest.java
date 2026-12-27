package org.commanderlab.xmage;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * R7-bridge-16: the lane that answers some choices with defaults starts only by its name. A launch
 * that names no lane, or an unknown one, is refused (AGENTS.md section 2: no default answers on a
 * reachable path without an explicit request).
 */
class XmageMainLaneSelectionTest {

    private static final String REQUESTS =
            "{\"request_id\":\"r1\",\"protocol_version\":\"2.0.0\","
                    + "\"message_type\":\"get_provider_version\"}\n"
                    + "{\"request_id\":\"r2\",\"protocol_version\":\"2.0.0\","
                    + "\"message_type\":\"shutdown_engine\"}\n";

    @TempDir
    Path temp;

    private record Run(int exit, String out, String err) {
    }

    @Test
    void aLaunchWithoutALaneNameIsRefused() throws Exception {
        assertRefused(launch());
    }

    @Test
    void anUnknownLaneNameIsRefused() throws Exception {
        assertRefused(launch("full-gmae"));
    }

    @Test
    void theLegacyLaneStartsByItsName() throws Exception {
        Run run = launch("legacy-jsonl");

        assertEquals(0, run.exit(), run.err());
        assertTrue(run.out().contains("\"request_id\":\"r1\""), run.out());
        assertTrue(run.out().contains("\"request_id\":\"r2\""), run.out());
    }

    private static void assertRefused(Run run) {
        assertEquals(2, run.exit(), run.err());
        assertEquals("", run.out(), "no request is answered");
        assertTrue(run.err().contains("BRIDGE_LANE_REQUIRED"), run.err());
        assertTrue(run.err().contains("full-game"), run.err());
        assertTrue(run.err().contains("legacy-jsonl"), run.err());
    }

    private Run launch(String... arguments) throws Exception {
        List<String> command = new ArrayList<>();
        command.add(Path.of(System.getProperty("java.home"), "bin", "java").toString());
        command.add("-Djava.awt.headless=true");
        command.add("-cp");
        command.add(System.getProperty("java.class.path"));
        command.add("org.commanderlab.xmage.Main");
        command.addAll(List.of(arguments));
        Path out = temp.resolve("out.txt");
        Path err = temp.resolve("err.txt");
        Process process = new ProcessBuilder(command)
                .redirectOutput(out.toFile())
                .redirectError(err.toFile())
                .start();
        try (OutputStream in = process.getOutputStream()) {
            in.write(REQUESTS.getBytes(StandardCharsets.UTF_8));
        } catch (java.io.IOException refusedBeforeReading) {
            // A refused launch may end before the requests are written.
        }
        if (!process.waitFor(120, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            throw new AssertionError("bridge process did not end");
        }
        return new Run(
                process.exitValue(),
                Files.readString(out, StandardCharsets.UTF_8),
                Files.readString(err, StandardCharsets.UTF_8));
    }
}
