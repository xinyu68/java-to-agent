package lab.ai;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.prompt.Prompt;
import org.springframework.ai.model.openai.autoconfigure.OpenAiChatAutoConfiguration;
import org.springframework.ai.model.tool.ToolCallingChatOptions;
import org.springframework.ai.model.tool.ToolCallingManager;
import org.springframework.ai.model.tool.autoconfigure.ToolCallingAutoConfiguration;
import org.springframework.ai.openai.OpenAiChatModel;
import org.springframework.ai.retry.autoconfigure.SpringAiRetryAutoConfiguration;
import org.springframework.ai.support.ToolCallbacks;
import org.springframework.boot.autoconfigure.AutoConfigurations;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;

import static java.nio.charset.StandardCharsets.UTF_8;
import static org.junit.jupiter.api.Assertions.*;

class ToolConversationTest {
    private static final ObjectMapper JSON = new ObjectMapper();

    String answer(ChatModel model, DeliveryTools tools) {
        var options = ToolCallingChatOptions.builder().toolCallbacks(ToolCallbacks.from(tools))
                .internalToolExecutionEnabled(false).build();
        var prompt = new Prompt("查询 T30，超时只能回答未知", options);
        var manager = ToolCallingManager.builder().build();
        var first = model.call(prompt);
        assertEquals("TOOL_CALLS", first.getResult().getMetadata().getFinishReason());
        var calls = first.getResult().getOutput().getToolCalls();
        if (calls.size() != 1 || !"query_delivery".equals(calls.getFirst().name())) {
            throw new IllegalStateException("unexpected_call");
        }
        var history = manager.executeToolCalls(prompt, first).conversationHistory();
        var second = model.call(new Prompt(history, options));
        if (second.hasToolCalls()) {
            return "tool_limit";
        }
        assertEquals("STOP", second.getResult().getMetadata().getFinishReason());
        return second.getResult().getOutput().getText();
    }

    @Test
    void timeoutStaysUnknown() throws IOException {
        verify(false, "未知");
    }

    @Test
    void neverExecuteTheSecondProposal() throws IOException {
        verify(true, "tool_limit");
    }

    void verify(boolean repeat, String expected) throws IOException {
        var received = new CopyOnWriteArrayList<JsonNode>();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/chat/completions", exchange -> {
            try (exchange) {
                received.add(JSON.readTree(exchange.getRequestBody()));
                String response = reply(received.size() == 1 || (repeat && received.size() == 2));
                byte[] body = response.getBytes(UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            String origin = "http://127.0.0.1:" + server.getAddress().getPort();
            new ApplicationContextRunner().withConfiguration(AutoConfigurations.of(
                    OpenAiChatAutoConfiguration.class, ToolCallingAutoConfiguration.class,
                    SpringAiRetryAutoConfiguration.class))
                    .withPropertyValues("spring.ai.openai.chat.base-url=" + origin,
                            "spring.ai.openai.chat.api-key=local-placeholder",
                            "spring.ai.openai.chat.options.model=classroom",
                            "spring.ai.retry.max-attempts=1")
                    .run(ctx -> {
                        var model = ctx.getBean(OpenAiChatModel.class);
                        var count = new AtomicInteger();
                        var tools = new DeliveryTools(id -> {
                            assertEquals("T30", id);
                            count.incrementAndGet();
                            return new DeliveryTools.Delivery(id, "timeout");
                        });
                        String text = answer(model, tools);
                        assertEquals(expected, text);
                        assertEquals(1, count.get());
                        assertHistory(received);
                        System.out.println("模型 " + received.size() + " 工具 " + count.get() + " c1 timeout " + text);
                    });
        } finally {
            server.stop(0);
        }
    }

    void assertHistory(List<JsonNode> received) throws IOException {
        assertEquals(2, received.size());
        assertEquals("query_delivery", received.getFirst().at("/tools/0/function/name").asText());
        var messages = received.getLast().get("messages");
        var call = messages.get(messages.size() - 2);
        var tool = messages.get(messages.size() - 1);
        assertEquals("assistant", call.path("role").asText());
        assertEquals("c1", call.at("/tool_calls/0/id").asText());
        assertEquals("tool", tool.path("role").asText());
        assertEquals("c1", tool.path("tool_call_id").asText());
        var receipt = JSON.readTree(tool.path("content").asText());
        assertEquals("T30", receipt.path("order_id").asText());
        assertEquals("timeout", receipt.path("status").asText());
    }

    String reply(boolean offer) {
        String message = offer ? """
                {"role":"assistant","content":"","tool_calls":[
                  {"id":"c1","type":"function","function":{
                    "name":"query_delivery","arguments":"{\\"order_id\\":\\"T30\\"}"}}]}
                """ : """
                {"role":"assistant","content":"未知"}
                """;
        return """
                {"id":"local","object":"chat.completion","created":1,"model":"classroom",
                 "choices":[{"index":0,"message":%s,"finish_reason":"%s"}]}
                """.formatted(message, offer ? "tool_calls" : "stop");
    }
}
