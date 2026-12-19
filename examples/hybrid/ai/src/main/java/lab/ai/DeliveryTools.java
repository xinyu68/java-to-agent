package lab.ai;

import java.time.Duration;
import java.util.Set;
import java.util.function.Function;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

public final class DeliveryTools {
    public record Delivery(String order_id, String status) {}

    private final Function<String, Delivery> lookup;

    public DeliveryTools(Function<String, Delivery> lookup) {
        this.lookup = lookup;
    }

    @Tool(name = "query_delivery",
            description = "只读查询发放，empty 表示查空，sent 表示已发放，timeout 表示未知")
    public Delivery query(@ToolParam(description = "订单号，如 A17") String order_id) {
        if (order_id == null || !order_id.matches("[A-Z][0-9]{2}")) {
            throw new IllegalArgumentException("invalid_order_id");
        }
        Delivery result = lookup.apply(order_id);
        if (result == null || !order_id.equals(result.order_id()) || result.status() == null
                || !Set.of("empty", "timeout", "sent", "not_found").contains(result.status())) {
            throw new IllegalStateException("invalid_delivery");
        }
        return result;
    }

    public static DeliveryTools classroom() {
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(1));
        factory.setReadTimeout(Duration.ofSeconds(2));
        var client = RestClient.builder()
                .requestFactory(factory)
                .baseUrl("http://127.0.0.1:8021")
                .defaultHeader("Authorization", "Bearer demo-a").build();
        return new DeliveryTools(id -> {
            try {
                return client.get().uri("/delivery/{id}", id).retrieve().body(Delivery.class);
            } catch (HttpClientErrorException.NotFound missing) {
                return new Delivery(id, "not_found");
            } catch (RestClientException unavailable) {
                throw new IllegalStateException("delivery_unavailable");
            }
        });
    }
}
