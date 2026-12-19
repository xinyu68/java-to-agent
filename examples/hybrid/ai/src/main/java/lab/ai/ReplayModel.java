package lab.ai;

import java.time.Duration;
import java.util.List;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.chat.model.Generation;
import org.springframework.ai.chat.prompt.Prompt;
import reactor.core.publisher.Flux;

public final class ReplayModel implements ChatModel {
    public static ChatResponse reply(String text) {
        return new ChatResponse(List.of(new Generation(new AssistantMessage(text))));
    }

    @Override
    public ChatResponse call(Prompt prompt) {
        return reply("收到 " + prompt.getUserMessage().getText());
    }

    @Override
    public Flux<ChatResponse> stream(Prompt prompt) {
        return Flux.just("收到 ", prompt.getUserMessage().getText())
                .delayElements(Duration.ofMillis(250))
                .map(ReplayModel::reply);
    }
}
