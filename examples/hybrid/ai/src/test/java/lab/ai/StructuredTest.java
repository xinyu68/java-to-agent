package lab.ai;

import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.converter.BeanOutputConverter;

import static org.junit.jupiter.api.Assertions.*;

class StructuredTest {
    enum State { EMPTY, SENT, UNKNOWN }

    record Report(String orderId, State state) {
        Report {
            if (orderId == null || !orderId.matches("[A-Z][0-9]{2}") || state == null) {
                throw new IllegalArgumentException("invalid_report");
            }
        }
    }

    Report check(String orderId, State evidence, String fixture) {
        var converter = new BeanOutputConverter<>(Report.class);
        var client = ChatClient.create(prompt -> {
            assertTrue(prompt.getContents().contains("orderId"));
            return ReplayModel.reply(fixture);
        });
        Report result = client.prompt().user("输出 " + orderId + " 的状态 " + evidence)
                .call().entity(converter);
        if (result == null || !orderId.equals(result.orderId()) || evidence != result.state()) {
            throw new IllegalStateException("evidence_conflict");
        }
        return result;
    }

    @Test
    void valid() {
        String json = """
                {"orderId":"A17","state":"EMPTY"}
                """;
        Report result = check("A17", State.EMPTY, json);
        assertEquals(new Report("A17", State.EMPTY), result);
        System.out.println(result);
    }

    @Test
    void wrongOrder() {
        String json = """
                {"orderId":"D20","state":"EMPTY"}
                """;
        assertThrows(IllegalStateException.class, () -> check("A17", State.EMPTY, json));
    }

    @Test
    void missingState() {
        var error = assertThrows(RuntimeException.class,
                () -> check("A17", State.EMPTY, "{\"orderId\":\"A17\"}"));
        Throwable root = error;
        while (root.getCause() != null) {
            root = root.getCause();
        }
        assertInstanceOf(IllegalArgumentException.class, root);
        assertEquals("invalid_report", root.getMessage());
    }

    @Test
    void sameOrderWrongState() {
        var error = assertThrows(IllegalStateException.class,
                () -> check("A17", State.EMPTY, "{\"orderId\":\"A17\",\"state\":\"SENT\"}"));
        assertEquals("evidence_conflict", error.getMessage());
    }
}
