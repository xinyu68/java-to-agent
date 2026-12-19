package lab.history;

import java.net.URI;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import javax.servlet.http.HttpServletRequest;
import javax.validation.Valid;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.BindingResult;
import org.springframework.web.bind.WebDataBinder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.InitBinder;
import org.springframework.web.bind.annotation.ModelAttribute;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.util.UriComponentsBuilder;

@RestController
public class HistoryController {
    private final RestTemplate client;
    private final String upstream;

    public HistoryController(RestTemplate client, @Value("${history.python.url}") String upstream) {
        this.client = client;
        this.upstream = upstream;
    }

    @InitBinder
    void bind(WebDataBinder binder) {
        binder.setAllowedFields("limit", "cursor");
    }

    @GetMapping("/tasks")
    public ResponseEntity<byte[]> list(@Valid @ModelAttribute HistoryQuery query,
                                       BindingResult errors, HttpServletRequest request) {
        List<String> keys = Collections.list(request.getHeaders("X-Demo-Key"));
        if (keys.size() != 1 || !("demo-a".equals(keys.get(0)) || "demo-b".equals(keys.get(0)))) {
            return ResponseEntity.status(401).build();
        }
        for (Map.Entry<String, String[]> item : request.getParameterMap().entrySet()) {
            String name = item.getKey();
            if (!("limit".equals(name) || "cursor".equals(name)) || item.getValue().length != 1) {
                return ResponseEntity.status(422).build();
            }
        }
        if (errors.hasErrors()) {
            return ResponseEntity.status(422).build();
        }
        UriComponentsBuilder url = UriComponentsBuilder.fromHttpUrl(upstream)
                .pathSegment("tasks").queryParam("limit", query.getLimit());
        if (query.getCursor() != null) {
            url.queryParam("cursor", query.getCursor());
        }
        URI uri = url.build().encode().toUri();
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-Demo-Key", keys.get(0));
        try {
            byte[] body = client.exchange(uri, HttpMethod.GET, new HttpEntity<>(headers),
                    byte[].class).getBody();
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(body);
        } catch (HttpClientErrorException rejected) {
            return ResponseEntity.status(rejected.getRawStatusCode()).build();
        } catch (RestClientException failure) {
            return ResponseEntity.status(502).build();
        }
    }
}
