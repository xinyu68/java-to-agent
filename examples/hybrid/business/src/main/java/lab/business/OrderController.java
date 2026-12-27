package lab.business;

import java.util.HashMap;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
public class OrderController {
    private static final Map<String, Order> ROWS = new HashMap<>();

    static {
        ROWS.put("A17", new Order("alice", "普通", "paid", "empty"));
        ROWS.put("D20", new Order("alice", "普通", "paid", "sent"));
        ROWS.put("T30", new Order("alice", "普通", "paid", "timeout"));
        ROWS.put("P40", new Order("alice", "预售", "paid", "empty"));
        ROWS.put("U50", new Order("alice", "普通", "unpaid", "empty"));
        ROWS.put("B01", new Order("bob", "普通", "paid", "empty"));
        ROWS.put("A18", new Order("alice", "普通", "paid", "empty"));
    }

    private static class Order {
        final String owner, kind, payment, delivery;

        Order(String owner, String kind, String payment, String delivery) {
            this.owner = owner;
            this.kind = kind;
            this.payment = payment;
            this.delivery = delivery;
        }
    }

    @GetMapping("/{kind:order|payment|delivery}/{id}")
    public Map<String, String> read(@RequestAttribute String owner, @PathVariable String kind,
                                    @PathVariable String id) {
        if (!id.matches("[A-Z][0-9]{2}")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        Order row = ROWS.get(id);
        String value;
        if (row == null || !row.owner.equals(owner)) {
            if (!"order".equals(kind)) {
                throw new ResponseStatusException(HttpStatus.NOT_FOUND);
            }
            value = "not_found";
        } else if ("order".equals(kind)) {
            value = row.kind;
        } else {
            value = "payment".equals(kind) ? row.payment : row.delivery;
        }
        Map<String, String> result = new HashMap<>();
        result.put("order_id", id);
        result.put("status", value);
        return result;
    }

    static boolean eligible(String owner, String id) {
        Order row = ROWS.get(id);
        return row != null && row.owner.equals(owner) && "普通".equals(row.kind)
                && "paid".equals(row.payment) && "empty".equals(row.delivery);
    }
}
