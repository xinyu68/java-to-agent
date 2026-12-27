package lab.ai;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.chat.model.Generation;
import org.springframework.ai.chat.prompt.Prompt;
import org.springframework.ai.model.tool.ToolCallingChatOptions;
import org.springframework.ai.model.tool.ToolCallingManager;
import org.springframework.ai.support.ToolCallbacks;

import static org.junit.jupiter.api.Assertions.*;

class ToolTest {
    @Test
    void read() {
        var tools = new DeliveryTools(id -> new DeliveryTools.Delivery(id, "empty"));
        var options = ToolCallingChatOptions.builder().toolCallbacks(ToolCallbacks.from(tools)).build();
        var prompt = new Prompt("查询 A17 的发放状态", options);

        var call = new AssistantMessage.ToolCall("c1", "function", "query_delivery",
                "{\"order_id\":\"A17\"}");
        var message = AssistantMessage.builder().content("").toolCalls(List.of(call)).build();
        var proposal = new ChatResponse(List.of(new Generation(message)));

        var manager = ToolCallingManager.builder().build();
        var result = manager.executeToolCalls(prompt, proposal);
        var output = (ToolResponseMessage) result.conversationHistory().getLast();
        var item = output.getResponses().getFirst();
        assertEquals("c1", item.id());
        assertTrue(item.responseData().contains("empty"));
        System.out.println(item.responseData());
    }

    @Test
    void invalidInput() {
        var tools = new DeliveryTools(id -> fail("不应访问下游"));
        assertThrows(IllegalArgumentException.class, () -> tools.query("A/17"));
    }

    @Test
    void mismatchedId() {
        var tools = new DeliveryTools(id -> new DeliveryTools.Delivery("P40", "empty"));
        assertThrows(IllegalStateException.class, () -> tools.query("A17"));
    }

    @Test
    void unknownIsNotEmpty() {
        var tools = new DeliveryTools(id -> new DeliveryTools.Delivery(id, "timeout"));
        assertEquals("timeout", tools.query("T30").status());
    }

    @Test
    void unknownStatusIsRejected() {
        var tools = new DeliveryTools(id -> new DeliveryTools.Delivery(id, "delayed"));
        var error = assertThrows(IllegalStateException.class, () -> tools.query("T30"));
        assertEquals("invalid_delivery", error.getMessage());
    }
}
