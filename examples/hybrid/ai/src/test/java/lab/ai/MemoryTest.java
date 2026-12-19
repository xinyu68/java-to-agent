package lab.ai;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.MessageChatMemoryAdvisor;
import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.ai.chat.memory.MessageWindowChatMemory;

import static org.junit.jupiter.api.Assertions.assertEquals;

class MemoryTest {
    private final ChatMemory memory = MessageWindowChatMemory.builder().maxMessages(4).build();
    private final ChatClient client = ChatClient.builder(p -> ReplayModel.reply(
            "用户消息数 " + p.getUserMessages().size()))
            .defaultAdvisors(MessageChatMemoryAdvisor.builder(memory).build()).build();

    String ask(String key, String question) {
        return client.prompt().advisors(a -> a.param(ChatMemory.CONVERSATION_ID, key))
                .user(question).call().content();
    }

    @Test
    void twoUsers() {
        var answers = List.of(ask("a:1", "A17"), ask("a:1", "刚才哪一单？"), ask("b:1", "刚才哪一单？"));
        assertEquals(List.of("用户消息数 1", "用户消息数 2", "用户消息数 1"), answers);
        assertEquals(4, memory.get("a:1").size());
        memory.clear("a:1");
        assertEquals("用户消息数 1", ask("a:1", "重新开始"));
        System.out.println(answers);
    }
}
