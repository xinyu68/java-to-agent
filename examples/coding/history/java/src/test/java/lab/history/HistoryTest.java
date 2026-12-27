package lab.history;

import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestTemplate;

@SpringBootTest(properties = "history.python.url=http://localhost:8030")
@AutoConfigureMockMvc
class HistoryTest {
    private static final String BASE = "http://localhost:8030/tasks?limit=";
    private static final String KEY = "X-Demo-Key";
    private static final String CURSOR = "00000000000000000000000000000002";
    private static final String BODY = "{\"items\":[],\"next_cursor\":null}";

    @Autowired
    private MockMvc api;

    @Autowired
    private RestTemplate http;

    private MockRestServiceServer upstream;

    @BeforeEach
    void prepare() {
        upstream = MockRestServiceServer.createServer(http);
    }

    @Test
    void defaultsAndOwnership() throws Exception {
        upstream.expect(requestTo(BASE + "2")).andExpect(header(KEY, "demo-b"))
                .andRespond(withSuccess(BODY, MediaType.APPLICATION_JSON));
        upstream.expect(requestTo(BASE + "2")).andExpect(header(KEY, "demo-a"))
                .andRespond(withSuccess(BODY, MediaType.APPLICATION_JSON));
        api.perform(get("/tasks").header(KEY, "demo-b"))
                .andExpect(status().isOk()).andExpect(content().json(BODY, true));
        api.perform(get("/tasks").header(KEY, "demo-a").param("limit", "2"))
                .andExpect(status().isOk()).andExpect(content().json(BODY, true));
        upstream.verify();
    }

    @Test
    void cursorAndBusinessRejection() throws Exception {
        upstream.expect(requestTo(BASE + "50&cursor=" + CURSOR)).andExpect(header(KEY, "demo-a"))
                .andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY));
        api.perform(get("/tasks").header(KEY, "demo-a")
                        .param("cursor", CURSOR).param("limit", "50"))
                .andExpect(status().isUnprocessableEntity());
        upstream.verify();
    }

    @Test
    void invalidRequestsStopHere() throws Exception {
        for (String limit : new String[]{"", "0", "03", "2.0", "51"}) {
            api.perform(get("/tasks").header(KEY, "demo-a").param("limit", limit))
                    .andExpect(status().isUnprocessableEntity());
        }
        api.perform(get("/tasks").header(KEY, "demo-a").param("limit", "1", "2"))
                .andExpect(status().isUnprocessableEntity());
        api.perform(get("/tasks").header(KEY, "demo-a").param("owner", "bob"))
                .andExpect(status().isUnprocessableEntity());
        api.perform(get("/tasks").header(KEY, "demo-a").param("limit", "2").param("owner", "bob"))
                .andExpect(status().isUnprocessableEntity());
        api.perform(get("/tasks").header(KEY, "demo-a").param("cursor", ""))
                .andExpect(status().isUnprocessableEntity());
        api.perform(get("/tasks")).andExpect(status().isUnauthorized());
        api.perform(get("/tasks").header(KEY, "demo-a", "demo-b"))
                .andExpect(status().isUnauthorized());
        upstream.verify();
    }
}
