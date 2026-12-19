package lab.ai;

import dev.langchain4j.agent.tool.Tool;
import dev.langchain4j.agent.tool.ToolExecutionRequest;
import dev.langchain4j.data.message.AiMessage;
import dev.langchain4j.data.message.ToolExecutionResultMessage;
import dev.langchain4j.data.message.UserMessage;
import dev.langchain4j.model.chat.ChatModel;
import dev.langchain4j.model.chat.request.ChatRequest;
import dev.langchain4j.model.chat.response.ChatResponse;
import dev.langchain4j.service.AiServices;
import dev.langchain4j.service.V;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;

import static org.junit.jupiter.api.Assertions.assertEquals;

class FrameworkTest {
    interface Receipt {
        @dev.langchain4j.service.UserMessage("订单 {{id}}")
        String acknowledge(@V("id") String id);
    }

    @Test
    void sameRequest() {
        ChatModel replay = new ChatModel() {
            @Override
            public ChatResponse doChat(ChatRequest request) {
                var user = (UserMessage) request.messages().getLast();
                return ChatResponse.builder().aiMessage(AiMessage.from("收到 " + user.singleText())).build();
            }
        };
        var service = AiServices.create(Receipt.class, replay);
        String first = service.acknowledge("A17");

        String second = ChatClient.create(new ReplayModel()).prompt()
                .user(u -> u.text("订单 {id}").param("id", "A17")).call().content();
        assertEquals("收到 订单 A17", first);
        assertEquals(first, second);
        System.out.println(first + " / " + second);
    }

    static class DeliveryAdapter {
        private final DeliveryTools tools = new DeliveryTools(
                id -> new DeliveryTools.Delivery(id, "empty"));

        @Tool("按订单号只读查询发放")
        public String query_delivery(String order_id) {
            return tools.query(order_id).status();
        }
    }

    @Test
    void toolRoundTrip() {
        ChatModel replay = new ChatModel() {
            @Override
            public ChatResponse doChat(ChatRequest request) {
                if (request.messages().getLast() instanceof ToolExecutionResultMessage reply) {
                    assertEquals("c1", reply.id());
                    return ChatResponse.builder().aiMessage(AiMessage.from(reply.text())).build();
                }
                assertEquals("query_delivery", request.toolSpecifications().getFirst().name());
                var call = ToolExecutionRequest.builder().id("c1").name("query_delivery")
                        .arguments("{\"order_id\":\"A17\"}").build();
                return ChatResponse.builder().aiMessage(AiMessage.from(call)).build();
            }
        };
        var service = AiServices.builder(Receipt.class).chatModel(replay)
                .tools(new DeliveryAdapter()).maxSequentialToolsInvocations(2).build();
        assertEquals("empty", service.acknowledge("A17"));
    }
}
