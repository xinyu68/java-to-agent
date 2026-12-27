package lab.ai;

import java.util.List;
import java.util.Map;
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
    static final String COMMON = "A1 普通商品需检查付款后经过的分钟数";
    static final String PRESALE = "A2 预售商品先查约定日期";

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

    static SimpleVectorStore index(EmbeddingModel model) {
        var store = SimpleVectorStore.builder(model).build();
        store.add(List.of(new Document("A1", COMMON, Map.of("scope", "shared")),
                new Document("A2", PRESALE, Map.of("scope", "presale"))));
        return store;
    }

    static SearchRequest scope(String question, boolean canReadPresale, double minimum) {
        var query = SearchRequest.builder().query(question).topK(1).similarityThreshold(minimum);
        if (!canReadPresale) {
            query.filterExpression("scope == 'shared'");
        }
        return query.build();
    }

    static List<String> check(SimpleVectorStore store, SearchRequest query, List<String> expected) {
        var candidates = store.similaritySearch(query).stream().map(Document::getId).toList();
        assertEquals(expected, candidates);

        var advisor = QuestionAnswerAdvisor.builder(store).searchRequest(query).build();
        var client = ChatClient.builder(prompt -> ReplayModel.reply("收到问题"))
                .defaultAdvisors(advisor).build();
        var response = client.prompt().user(query.getQuery()).call().chatClientResponse();
        var docs = (List<?>) response.context().get(QuestionAnswerAdvisor.RETRIEVED_DOCUMENTS);
        var citations = docs.stream().map(Document.class::cast).map(Document::getId).toList();
        assertEquals(expected, citations);
        return citations;
    }

    @Test
    void retrieval() {
        var store = index(new Keywords());
        var blocked = check(store, scope(PRESALE, false, 0.8), List.of());
        var hit = check(store, scope("预售商品怎么查？", true, 0.8), List.of("A2"));
        var miss = check(store, scope("发票怎么开？", true, 0.8), List.of());
        check(store, scope("预订的商品怎么查？", true, 0.8), List.of());
        check(store, scope("普通商品怎么查？", false, 0.8), List.of("A1"));
        System.out.println("受限原文 " + blocked + " 预售 " + hit + " 发票 " + miss);
    }
}
