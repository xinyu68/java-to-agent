package lab.ai;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.LinkedHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.ai.support.ToolCallbacks;

import static org.junit.jupiter.api.Assertions.assertEquals;

class DeliveryRoutesTest {
    private static final ObjectMapper JSON = new ObjectMapper();

    @Test
    void ordinaryAndSpringHaveTheSameMeaning() throws Exception {
        var snapshot = new LinkedHashMap<String, String>();
        snapshot.put("A17", "empty");
        snapshot.put("D20", "sent");
        snapshot.put("T30", "timeout");
        snapshot.put("B01", "not_found");
        var reads = new AtomicInteger();
        var service = new DeliveryTools(id -> {
            reads.incrementAndGet();
            return new DeliveryTools.Delivery(id, snapshot.get(id));
        });
        var tool = ToolCallbacks.from(service)[0];
        assertEquals("query_delivery", tool.getToolDefinition().name());
        assertEquals(0, reads.get());
        for (String order : snapshot.keySet()) {
            var direct = service.query(order);
            var arguments = JSON.createObjectNode().put("order_id", order).toString();
            var viaTool = JSON.readValue(tool.call(arguments), DeliveryTools.Delivery.class);
            assertEquals(direct, viaTool);
            assertEquals(snapshot.get(order), viaTool.status());
            System.out.println(order + " " + direct.status() + " " + viaTool.status());
        }
        assertEquals(8, reads.get());
    }
}
