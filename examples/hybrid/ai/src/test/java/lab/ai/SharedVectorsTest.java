package lab.ai;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;
import org.springframework.ai.document.Document;
import org.springframework.ai.embedding.Embedding;
import org.springframework.ai.embedding.EmbeddingModel;
import org.springframework.ai.embedding.EmbeddingRequest;
import org.springframework.ai.embedding.EmbeddingResponse;

import static lab.ai.RulesTest.*;
import static org.junit.jupiter.api.Assertions.*;

class SharedVectorsTest {
    record Fixed(Map<String, float[]> documents, Map<String, float[]> questions) implements EmbeddingModel {
        private float[] checked(float[] vector) {
            assertNotNull(vector);
            assertEquals(512, vector.length);
            return vector;
        }

        public int dimensions() {
            return 512;
        }

        public float[] embed(Document document) {
            return checked(documents.get(document.getText()));
        }

        public EmbeddingResponse call(EmbeddingRequest request) {
            var texts = request.getInstructions();
            return new EmbeddingResponse(IntStream.range(0, texts.size())
                    .mapToObj(i -> new Embedding(checked(questions.get(texts.get(i))), i)).toList());
        }
    }

    @Test
    void sameInputs() throws IOException {
        Fixed vectors;
        try (var stream = getClass().getResourceAsStream("/rules-512.json")) {
            vectors = new ObjectMapper().readValue(stream, Fixed.class);
        }
        var store = index(vectors);
        var authorized = scope("预售商品怎么查？", true, 0.65);
        var results = List.of(
                check(store, scope(PRESALE, false, 0.65), List.of()),
                check(store, scope(PRESALE, true, 0.65), List.of("A2")),
                check(store, authorized, List.of("A2")),
                check(store, scope("预订的商品怎么查？", true, 0.65), List.of("A2")),
                check(store, scope("发票怎么开？", true, 0.65), List.of()));
        System.out.println("候选与引用 " + results);

        long[] nanos = new long[100];
        for (int i = -20; i < 100; i++) {
            long start = System.nanoTime();
            var hits = store.similaritySearch(authorized);
            long elapsed = System.nanoTime() - start;
            assertEquals(1, hits.size());
            if (i >= 0) {
                nanos[i] = elapsed;
            }
        }
        Arrays.sort(nanos);
        System.out.println("仅检索 中位微秒 " + (nanos[49] + nanos[50]) / 2000.0);
    }
}
