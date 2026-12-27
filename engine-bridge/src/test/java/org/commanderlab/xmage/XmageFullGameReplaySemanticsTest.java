package org.commanderlab.xmage;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.util.List;
import org.junit.jupiter.api.Test;

/** The replay record's semantic keys and offered digest (R7-bridge-13: built once, same values). */
class XmageFullGameReplaySemanticsTest {

    private static final JsonObject REQUEST = JsonParser.parseString(
            "{\"decision_class\":\"target\",\"minimum_selections\":1,\"maximum_selections\":1,"
                    + "\"context\":{},\"legal_options\":["
                    + "{\"option_id\":\"a\",\"option_type\":\"permanent\","
                    + "\"label\":\"Bear [1a2] 0f8fad5b-d9cb-469f-a165-70867728950e\"},"
                    + "{\"option_id\":\"b\",\"option_type\":\"permanent\",\"label\":\"Bear [3c4] "
                    + "7c9e6679-7425-40de-944b-e07fc1f90ae7\"},"
                    + "{\"option_id\":\"c\"}]}").getAsJsonObject();

    @Test
    void idsInLabelsAreMaskedAndEqualTextsAreNumbered() {
        assertEquals(
                List.of("permanent|Bear [id] <id>#1", "permanent|Bear [id] <id>#2", "generic|#1"),
                XmageFullGameReplay.semanticKeys(REQUEST.getAsJsonArray("legal_options")));
    }

    @Test
    void theOfferedDigestIsTheSha256OfTheBoundsAndTheSortedKeys() {
        assertEquals(
                XmageFullGameReplay.sha256(
                        "{\"decision_class\":\"target\",\"min\":1,\"max\":1,\"keys\":"
                                + "[\"generic|#1\",\"permanent|Bear [id] <id>#1\","
                                + "\"permanent|Bear [id] <id>#2\"]}"),
                XmageFullGameReplay.offeredDigest(REQUEST));
    }

    @Test
    void keysTheCallerAlreadyHoldsGiveTheSameDigestAndKeepTheirOrder() {
        List<String> keys = XmageFullGameReplay.semanticKeys(REQUEST.getAsJsonArray("legal_options"));
        List<String> optionOrder = List.copyOf(keys);

        assertEquals(
                XmageFullGameReplay.offeredDigest(REQUEST),
                XmageFullGameReplay.offeredDigest(REQUEST, keys));
        // chosen_keys are looked up by option position afterwards.
        assertEquals(optionOrder, keys);
    }
}
