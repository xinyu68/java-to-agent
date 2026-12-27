package lab.ai;

import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.AutoConfigurations;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;

import static org.junit.jupiter.api.Assertions.*;

class ModelChoiceTest {
    @AutoConfiguration
    static class ClassroomDefaults {
        @Bean
        @ConditionalOnMissingBean(ChatModel.class)
        ChatModel fallback() {
            return new ReplayModel();
        }
    }

    @Test
    void backOff() {
        var runner = new ApplicationContextRunner()
                .withConfiguration(AutoConfigurations.of(ClassroomDefaults.class));
        runner.run(ctx -> {
            assertEquals(1, ctx.getBeansOfType(ChatModel.class).size());
            assertTrue(ctx.containsBean("fallback"));
        });
        runner.withBean("custom", ChatModel.class, ReplayModel::new).run(ctx -> {
            assertEquals(1, ctx.getBeansOfType(ChatModel.class).size());
            assertTrue(ctx.containsBean("custom"));
            assertFalse(ctx.containsBean("fallback"));
        });
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class Models {
        @Bean
        AtomicInteger otherCalls() {
            return new AtomicInteger();
        }

        @Bean
        ChatModel replay() {
            return new ReplayModel();
        }

        @Bean
        ChatModel other(AtomicInteger otherCalls) {
            return prompt -> {
                otherCalls.incrementAndGet();
                return ReplayModel.reply("备用 " + prompt.getUserMessage().getText());
            };
        }

        @Bean
        ChatClient selected(@Qualifier("replay") ChatModel model) {
            return ChatClient.create(model);
        }
    }

    @Test
    void chooseByName() {
        new ApplicationContextRunner().withUserConfiguration(Models.class).run(ctx -> {
            assertEquals(2, ctx.getBeansOfType(ChatModel.class).size());
            var text = ctx.getBean(ChatClient.class).prompt().user("D20").call().content();
            int count = ctx.getBean(AtomicInteger.class).get();
            assertEquals("收到 D20", text);
            assertEquals(0, count);
            System.out.println(text + " / 备用调用 " + count);
        });
    }
}
