package lab.business;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/tasks")
public class TaskController {
    private final PythonClient python;
    private final Tickets tickets;
    private final ObjectMapper mapper;

    TaskController(PythonClient python, Tickets tickets, ObjectMapper mapper) {
        this.python = python;
        this.tickets = tickets;
        this.mapper = mapper;
    }

    private String path(String uid) {
        if (!uid.matches("[0-9a-f]{32}")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        return "/tasks/" + uid;
    }

    @PostMapping(consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<byte[]> submit(HttpServletRequest req, @RequestBody byte[] body) throws IOException {
        return python.call(req, "POST", "/tasks", body);
    }

    @GetMapping("/{uid}")
    public ResponseEntity<byte[]> get(HttpServletRequest req, @PathVariable String uid) throws IOException {
        return python.call(req, "GET", path(uid), null);
    }

    @GetMapping("/{uid}/events")
    public void events(HttpServletRequest req, @PathVariable String uid, HttpServletResponse res)
            throws IOException {
        python.relay(req, path(uid) + "/events", res);
    }

    @PostMapping("/{uid}/cancel")
    public ResponseEntity<byte[]> cancel(HttpServletRequest req, @PathVariable String uid) throws IOException {
        return python.call(req, "POST", path(uid) + "/cancel", null);
    }

    @PostMapping("/{uid}/approve")
    public ResponseEntity<byte[]> approve(HttpServletRequest req, @PathVariable String uid,
                                          @RequestAttribute String owner) throws IOException {
        ResponseEntity<byte[]> reserved = python.call(req, "POST", path(uid) + "/reserve", null);
        if (!reserved.getStatusCode().is2xxSuccessful()) {
            return reserved;
        }
        JsonNode task = mapper.readTree(reserved.getBody());
        if (!uid.equals(task.path("task_id").asText())) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY);
        }
        boolean completed = "SUCCEEDED".equals(task.path("status").asText());
        if (!completed && !"APPROVING".equals(task.path("status").asText())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT);
        }
        List<String> orders = new ArrayList<>();
        for (JsonNode row : task.path("results")) {
            if ("review".equals(row.path("status").asText())) {
                String id = row.path("order").asText();
                if (!OrderController.eligible(owner, id) || orders.contains(id)) {
                    throw new ResponseStatusException(HttpStatus.CONFLICT);
                }
                orders.add(id);
            }
        }
        if (orders.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT);
        }
        JsonNode proofs = task.path("receipts");
        if (!proofs.isMissingNode() && !proofs.isArray()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT);
        }
        if (completed || proofs.size() > 0) {
            List<String> pending = new ArrayList<>();
            for (JsonNode proof : proofs) {
                pending.add(proof.textValue());
            }
            if (!tickets.matches(owner, uid, orders, pending)) {
                throw new ResponseStatusException(HttpStatus.CONFLICT);
            }
            if (completed) {
                return reserved;
            }
        }
        List<String> receipts = new ArrayList<>();
        for (String order : orders) {
            receipts.add(tickets.issue(owner, uid, order));
        }
        if ("1".equals(req.getHeader("X-Demo-Lose-Reply"))) {
            throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT);
        }
        byte[] body = mapper.writeValueAsBytes(Collections.singletonMap("receipts", receipts));
        return python.call(req, "POST", path(uid) + "/approve", body);
    }

    @ExceptionHandler(IOException.class)
    public void upstreamError(IOException ex, HttpServletResponse res) throws IOException {
        if (!res.isCommitted()) {
            res.sendError(ex instanceof InterruptedIOException ? 504 : 502);
        }
    }
}
