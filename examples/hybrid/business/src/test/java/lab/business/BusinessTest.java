package lab.business;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.SpyBean;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.util.StreamUtils;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.doThrow;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest(properties = "spring.datasource.url=jdbc:h2:mem:business")
@AutoConfigureMockMvc
class BusinessTest {
    private static final String UID = "0123456789abcdef0123456789abcdef";
    private static final String TASK = "/tasks/" + UID;
    private static final String TRACE = "00-" + UID + "-0123456789abcdef-01";
    private static final String FRAMES = "event: status\ndata: {\"status\":\"RUNNING\"}\n\n"
            + "event: status\ndata: {\"status\":\"WAITING_APPROVAL\",\"note\":\"复核\"}\n\n";
    private static final AtomicReference<String> RECEIVED = new AtomicReference<>();
    private static final AtomicReference<String> RESERVATION = new AtomicReference<>();
    private static final AtomicInteger CONFIRMATIONS = new AtomicInteger();
    private static HttpServer stub;

    @Autowired MockMvc mvc;
    @Autowired JdbcTemplate db;
    @SpyBean Tickets tickets;

    @BeforeEach
    void resetInMemoryFixture() {
        db.update("DELETE FROM tickets WHERE task_id = ?", UID);
        CONFIRMATIONS.set(0);
        RESERVATION.set(reservation("T30", "unknown", "[]"));
    }

    private static String reservation(String second, String state, String receipts) {
        return "{\"status\":\"APPROVING\",\"task_id\":\"" + UID
                + "\",\"results\":[{\"order\":\"A17\",\"status\":\"review\"},"
                + "{\"order\":\"" + second + "\",\"status\":\"" + state
                + "\"}],\"receipts\":" + receipts + "}";
    }

    @DynamicPropertySource
    static void start(DynamicPropertyRegistry props) throws IOException {
        stub = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        stub.createContext("/tasks", BusinessTest::reply);
        stub.start();
        props.add("hybrid.python.url", () -> "http://127.0.0.1:" + stub.getAddress().getPort());
    }

    @AfterAll
    static void stop() {
        stub.stop(0);
    }

    private static void reply(HttpExchange exchange) throws IOException {
        String path = exchange.getRequestURI().getPath();
        String body = StreamUtils.copyToString(exchange.getRequestBody(), StandardCharsets.UTF_8);
        String type = "application/json";
        int code = 200;
        if (!"demo-a".equals(exchange.getRequestHeaders().getFirst("X-Demo-Key"))) {
            code = 404;
            body = "{}";
        } else if (path.equals("/tasks")) {
            code = 202;
            RECEIVED.set(exchange.getRequestHeaders().getFirst("Idempotency-Key") + " "
                    + exchange.getRequestHeaders().getFirst("traceparent"));
        } else if (path.endsWith("/events")) {
            type = "text/event-stream;charset=UTF-8";
            body = FRAMES;
        } else if (!"business".equals(exchange.getRequestHeaders().getFirst("X-Lab-Caller"))) {
            code = 403;
            body = "{}";
        } else if (path.endsWith("/reserve")) {
            body = RESERVATION.get();
        } else if (path.endsWith("/approve")) {
            CONFIRMATIONS.incrementAndGet();
        }
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", type);
        exchange.sendResponseHeaders(code, bytes.length);
        exchange.getResponseBody().write(bytes);
        exchange.close();
    }

    @Test
    void deliveryIsScoped() throws Exception {
        mvc.perform(get("/delivery/A17")).andExpect(status().isUnauthorized());
        mvc.perform(get("/delivery/A17").header("Authorization", "Bearer demo-b"))
                .andExpect(status().isNotFound());
        mvc.perform(get("/delivery/A17").header("Authorization", "Bearer demo-a"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.status").value("empty"));
        mvc.perform(get("/delivery/T30").header("X-Demo-Key", "demo-a").header("traceparent", TRACE))
                .andExpect(status().isOk()).andExpect(header().string("X-Trace-Id", UID))
                .andExpect(jsonPath("$.status").value("timeout"));
        mvc.perform(get("/order/A17").header("X-Demo-Key", "demo-b"))
                .andExpect(jsonPath("$.status").value("not_found"));
    }

    @Test
    void submitKeepsHeadersAndBody() throws Exception {
        String body = "{\"orders\":[\"A17\"],\"minute\":20}";
        mvc.perform(post("/tasks").contentType("application/json").content(body)
                        .header("Authorization", "Bearer demo-a").header("Idempotency-Key", "p1")
                        .header("traceparent", TRACE))
                .andExpect(status().isAccepted()).andExpect(content().string(body));
        assertEquals("p1 " + TRACE, RECEIVED.get());
    }

    @Test
    void relayPreservesFramesAndErrors() throws Exception {
        mvc.perform(get(TASK + "/events").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isOk()).andExpect(content().contentTypeCompatibleWith("text/event-stream"))
                .andExpect(content().bytes(FRAMES.getBytes(StandardCharsets.UTF_8)));
        mvc.perform(get(TASK + "/events").header("X-Demo-Key", "demo-b"))
                .andExpect(status().isNotFound()).andExpect(content().contentType("application/json"));
    }

    @Test
    void approvalReusesCommittedTicket() throws Exception {
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-b"))
                .andExpect(status().isNotFound());
        assertEquals(0, db.queryForObject("SELECT COUNT(*) FROM tickets", Integer.class));
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a")
                        .header("X-Demo-Lose-Reply", "1"))
                .andExpect(status().isGatewayTimeout());
        String number = db.queryForObject("SELECT ticket_id FROM tickets", String.class);
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.receipts[0]").value(number));
        assertEquals(1, db.queryForObject("SELECT COUNT(*) FROM tickets", Integer.class));
    }

    @Test
    void validateAllBeforeFirstWrite() throws Exception {
        for (String next : new String[] {"P40", "A17"}) {
            RESERVATION.set(reservation(next, "review", "[]"));
            mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                    .andExpect(status().isConflict());
            assertEquals(0, count());
            assertEquals(0, CONFIRMATIONS.get());
        }
    }

    @Test
    void recoverBetweenTwoOrders() throws Exception {
        RESERVATION.set(reservation("A18", "review", "[]"));
        doThrow(new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT)).doCallRealMethod()
                .when(tickets).issue("alice", UID, "A18");
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isGatewayTimeout());
        assertEquals(1, count());
        assertEquals(0, CONFIRMATIONS.get());
        String first = number("A17");
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.receipts[0]").value(first))
                .andExpect(jsonPath("$.receipts[1]").value(number("A18")));
        assertEquals(first, number("A17"));
        assertEquals(2, count());
        assertEquals(1, CONFIRMATIONS.get());
    }

    @Test
    void ledgerWinsOverConflictingProof() throws Exception {
        db.update("INSERT INTO tickets VALUES (?,?,?,?)", "alice", UID, "A17", "T-7");
        RESERVATION.set(reservation("T30", "unknown", "[\"T-8\"]"));
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isConflict());
        assertEquals(0, CONFIRMATIONS.get());
        assertEquals("T-7", number("A17"));
        RESERVATION.set(reservation("T30", "unknown", "[]"));
        mvc.perform(post(TASK + "/approve").header("X-Demo-Key", "demo-a"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.receipts[0]").value("T-7"));
        assertEquals(1, CONFIRMATIONS.get());
        assertEquals(1, count());
    }

    private int count() {
        return db.queryForObject("SELECT COUNT(*) FROM tickets WHERE task_id=?", Integer.class, UID);
    }

    private String number(String order) {
        return db.queryForObject("SELECT ticket_id FROM tickets WHERE owner_id=? AND task_id=? AND order_id=?",
                String.class, "alice", UID, order);
    }
}
