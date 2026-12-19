package lab.ai;

import java.util.List;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.vectorstore.QuestionAnswerAdvisor;
import org.springframework.ai.document.Document;
import org.springframework.ai.embedding.Embedding;
import org.springframework.ai.embedding.EmbeddingModel;
import org.springframework.ai.embedding.EmbeddingRequest;
import org.springframework.ai.embedding.EmbeddingResponse;
import org.springframework.ai.vectorstore.SearchRequest;
import org.springframework.ai.vectorstore.SimpleVectorStore;

import static org.junit.jupiter.api.Assertions.assertEquals;

class RulesTest {
    static class Keywords implements EmbeddingModel {
        float[] encode(String text) {
            return new float[] { text.contains("普通") ? 1 : 0, text.contains("预售") ? 1 : 0, 0.1f };
        }

        public float[] embed(Document doc) {
            return encode(doc.getText());
        }

        public EmbeddingResponse call(EmbeddingRequest request) {
            List<String> texts = request.getInstructions();
            return new EmbeddingResponse(IntStream.range(0, texts.size())
                    .mapToObj(i -> new Embedding(encode(texts.get(i)), i)).toList());
        }
    }

    @Test
    void retrieval() {
        var store = SimpleVectorStore.builder(new Keywords()).build();
        store.add(List.of(new Document("A1 普通商品需检查付款后经过的分钟数"),
                new Document("A2 预售商品先查约定日期")));
        var search = SearchRequest.builder().topK(1).similarityThreshold(0.8).build();
        var advisor = QuestionAnswerAdvisor.builder(store).searchRequest(search).build();
        var client = ChatClient.builder(prompt -> {
            String augmented = prompt.getUserMessage().getText();
            return ReplayModel.reply(augmented.contains("A2 预售商品先查约定日期")
                    ? "命中 A2" : "没有 A2 证据");
        }).defaultAdvisors(advisor).build();
        String hit = client.prompt().user("预售商品怎么查？").call().content();
        String miss = client.prompt().user("发票怎么开？").call().content();
        assertEquals("命中 A2", hit);
        assertEquals("没有 A2 证据", miss);
        System.out.println(hit + " / " + miss);
    }
}
