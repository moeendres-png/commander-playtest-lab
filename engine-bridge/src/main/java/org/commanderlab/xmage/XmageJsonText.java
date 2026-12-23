package org.commanderlab.xmage;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;

import java.util.Map;

/**
 * The text of {@link JsonElement#toString()}, written straight into one {@link StringBuilder}.
 *
 * <p>Every decision writes its two views for their hashes and once more for the answer. Through
 * Gson's writer that was 14 % of a game's Java time (#2485). The text is the same character for
 * character ({@code XmageJsonTextTest}), so no hash and no frame changes.</p>
 */
final class XmageJsonText {

    private static final char[] HEX = "0123456789abcdef".toCharArray();
    private static final int INITIAL_CAPACITY = 16 * 1024;

    private XmageJsonText() {
    }

    static String of(JsonElement element) {
        StringBuilder out = new StringBuilder(INITIAL_CAPACITY);
        write(element, out);
        return out.toString();
    }

    private static void write(JsonElement element, StringBuilder out) {
        if (element instanceof JsonObject object) {
            out.append('{');
            boolean first = true;
            for (Map.Entry<String, JsonElement> entry : object.entrySet()) {
                if (!first) {
                    out.append(',');
                }
                first = false;
                quote(entry.getKey(), out);
                out.append(':');
                write(entry.getValue(), out);
            }
            out.append('}');
        } else if (element instanceof JsonArray array) {
            out.append('[');
            for (int i = 0; i < array.size(); i++) {
                if (i > 0) {
                    out.append(',');
                }
                write(array.get(i), out);
            }
            out.append(']');
        } else if (element instanceof JsonPrimitive primitive) {
            if (primitive.isString()) {
                quote(primitive.getAsString(), out);
            } else {
                out.append(primitive.getAsString());
            }
        } else {
            out.append("null");
        }
    }

    private static void quote(String text, StringBuilder out) {
        out.append('"');
        int written = 0;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c >= ' ' && c != '"' && c != '\\' && c != '\u2028' && c != '\u2029') {
                continue;
            }
            out.append(text, written, i);
            written = i + 1;
            switch (c) {
                case '"' -> out.append("\\\"");
                case '\\' -> out.append("\\\\");
                case '\t' -> out.append("\\t");
                case '\b' -> out.append("\\b");
                case '\n' -> out.append("\\n");
                case '\r' -> out.append("\\r");
                case '\f' -> out.append("\\f");
                default -> out.append("\\u")
                        .append(HEX[c >> 12]).append(HEX[(c >> 8) & 15])
                        .append(HEX[(c >> 4) & 15]).append(HEX[c & 15]);
            }
        }
        out.append(text, written, text.length()).append('"');
    }
}
