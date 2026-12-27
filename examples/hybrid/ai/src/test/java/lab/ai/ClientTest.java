package lab.ai;

import java.time.Duration;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.prompt.Prompt;
import reactor.core.publisher.SignalType;

import static org.junit.jupiter.api.Assertions.*;

class ClientTest {
    @Test
    void model() {
        var response = new ReplayModel().call(new Prompt("A17"));
        String text = response.getResult().getOutput().getText();
        assertEquals("收到 A17", text);
        System.out.println(text);
    }

    @Test
    void template() {
        ChatModel probe = prompt -> {
            assertEquals("只复述订单号", prompt.getSystemMessage().getText());
            return new ReplayModel().call(prompt);
        };
        var client = ChatClient.builder(probe).defaultSystem("只复述订单号").build();
        String text = client.prompt()
                .user(u -> u.text("订单 {id}").param("id", "A17"))
                .call().content();
        assertEquals("收到 订单 A17", text);
        System.out.println(text);
    }

    @Test
    void channel() {
        ChatModel probe = prompt -> {
            assertEquals("只复述订单号", prompt.getSystemMessage().getText());
            assertEquals("订单 A17，渠道 app", prompt.getUserMessage().getText());
            return new ReplayModel().call(prompt);
        };
        String reply = ChatClient.builder(probe).defaultSystem("只复述订单号").build()
                .prompt().user(u -> u.text("订单 {id}，渠道 {channel}")
                        .param("id", "A17").param("channel", "app"))
                .call().content();
        assertEquals("收到 订单 A17，渠道 app", reply);
    }

    @Test
    void events() {
        var events = new AiApplication().stream().collectList().block(Duration.ofSeconds(5));
        assertNotNull(events);
        assertEquals(3, events.size());
        assertEquals("delta", events.get(0).event());
        assertEquals("收到 A17", events.get(0).data() + events.get(1).data());
        assertEquals("done", events.getLast().event());
    }

    @Test
    void stopAfterFirst() {
        var cancelled = new AtomicBoolean();
        var events = new AiApplication().stream()
                .doOnCancel(() -> cancelled.set(true)).take(1)
                .collectList().block(Duration.ofSeconds(5));
        assertNotNull(events);
        assertEquals(1, events.size());
        assertEquals("delta", events.getFirst().event());
        assertTrue(cancelled.get());
    }

    @Test
    void lastTextDoesNotProveCompletion() {
        var terminal = new AtomicReference<SignalType>();
        var events = new AiApplication().stream().doFinally(terminal::set)
                .take(2).collectList().block(Duration.ofSeconds(5));
        assertNotNull(events);
        assertEquals(2, events.size());
        assertEquals("收到 A17", events.getFirst().data() + events.getLast().data());
        assertTrue(events.stream().allMatch(event -> "delta".equals(event.event())));
        assertEquals(SignalType.CANCEL, terminal.get());
    }
}
