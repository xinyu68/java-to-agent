package lab.business;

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
}
