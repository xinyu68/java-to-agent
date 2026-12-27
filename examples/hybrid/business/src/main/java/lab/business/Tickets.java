package lab.business;

import java.util.List;
import java.util.UUID;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class Tickets {
    private final JdbcTemplate db;

    Tickets(JdbcTemplate db) {
        this.db = db;
        db.execute("CREATE TABLE IF NOT EXISTS tickets (" +
                "owner_id VARCHAR(16), task_id CHAR(32), order_id CHAR(3), ticket_id VARCHAR(40) NOT NULL," +
                "PRIMARY KEY (owner_id, task_id, order_id))");
    }

    String issue(String owner, String taskId, String order) {
        String number = "T-" + UUID.randomUUID();
        try {
            db.update("INSERT INTO tickets (owner_id, task_id, order_id, ticket_id) VALUES (?, ?, ?, ?)",
                    owner, taskId, order, number);
            return number;
        } catch (DuplicateKeyException alreadyIssued) {
            return db.queryForObject("SELECT ticket_id FROM tickets " +
                            "WHERE owner_id = ? AND task_id = ? AND order_id = ?",
                    String.class, owner, taskId, order);
        }
    }

    /**
     * 按已核验的复核顺序对照业务账本，不接受换单、换号或缺少记录
     */
    boolean matches(String owner, String taskId, List<String> orders, List<String> receipts) {
        if (orders.size() != receipts.size()) {
            return false;
        }
        for (int i = 0; i < orders.size(); i++) {
            List<String> actual = db.queryForList("SELECT ticket_id FROM tickets " +
                    "WHERE owner_id = ? AND task_id = ? AND order_id = ?",
                    String.class, owner, taskId, orders.get(i));
            if (actual.size() != 1 || !actual.get(0).equals(receipts.get(i))) {
                return false;
            }
        }
        return true;
    }
}
