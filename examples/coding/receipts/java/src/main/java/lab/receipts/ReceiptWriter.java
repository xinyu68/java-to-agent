package lab.receipts;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class ReceiptWriter {
    private static final ObjectMapper MAPPER = new ObjectMapper();

    /**
     * 读取已经开出的票号，查询范围由服务端提供
     */
    public interface Ledger {
        String find(String owner, String task, String order);
    }

    /**
     * 保留调用方给出的遍历顺序，每个元素携带自己的关联键
     */
    public static ObjectNode encode(Ledger ledger, String owner, String task, List<String> orders) {
        if (orders.isEmpty() || orders.size() > 8 || new HashSet<>(orders).size() != orders.size()) {
            throw new IllegalArgumentException("invalid orders");
        }
        ObjectNode result = MAPPER.createObjectNode().put("version", 2);
        ArrayNode items = result.putArray("items");
        Set<String> seen = new HashSet<>();
        for (String order : orders) {
            if (order == null || !order.matches("[A-Z][0-9]{2}")) {
                throw new IllegalArgumentException("invalid order");
            }
            String ticket = ledger.find(owner, task, order);
            if (ticket == null || !ticket.matches("T-[A-Za-z0-9-]{1,88}") || !seen.add(ticket)) {
                throw new IllegalArgumentException("invalid ticket");
            }
            items.addObject().put("order_id", order).put("ticket_id", ticket);
        }
        return result;
    }

    public static void main(String[] args) {
        Ledger sample = (user, task, order) -> {
            if ("alice".equals(user) && "J1".equals(task)) {
                if ("A17".equals(order)) {
                    return "T-1001";
                }
                if ("A18".equals(order)) {
                    return "T-1002";
                }
            }
            return null;
        };
        System.out.println(encode(sample, "alice", "J1", Arrays.asList("A18", "A17")));
    }
}
