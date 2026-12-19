package lab.business;

import java.io.IOException;
import java.io.InputStream;
import javax.annotation.PreDestroy;
import javax.servlet.ServletOutputStream;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import org.apache.http.HttpEntity;
import org.apache.http.client.config.RequestConfig;
import org.apache.http.client.methods.CloseableHttpResponse;
import org.apache.http.client.methods.HttpUriRequest;
import org.apache.http.client.methods.RequestBuilder;
import org.apache.http.entity.ContentType;
import org.apache.http.entity.ByteArrayEntity;
import org.apache.http.impl.client.CloseableHttpClient;
import org.apache.http.impl.client.HttpClients;
import org.apache.http.util.EntityUtils;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Component;

@Component
public class PythonClient {
    private final String base;
    private final CloseableHttpClient http = pool(8, 4000);
    private final CloseableHttpClient streams = pool(4, 20000);

    PythonClient(@Value("${hybrid.python.url}") String base) {
        this.base = base;
    }

    private static CloseableHttpClient pool(int size, int idleMillis) {
        RequestConfig config = RequestConfig.custom()
                .setConnectionRequestTimeout(500)
                .setConnectTimeout(1000)
                .setSocketTimeout(idleMillis)
                .build();
        return HttpClients.custom()
                .setMaxConnTotal(size).setMaxConnPerRoute(size)
                .disableAutomaticRetries().disableRedirectHandling().disableCookieManagement()
                .setDefaultRequestConfig(config).build();
    }

    private HttpUriRequest request(HttpServletRequest in, String method, String path, byte[] data) {
        RequestBuilder out = RequestBuilder.create(method).setUri(base + path)
                .setHeader("X-Demo-Key", (String) in.getAttribute("demoKey"))
                .setHeader("traceparent", (String) in.getAttribute("traceparent"));
        if (path.endsWith("/reserve") || path.endsWith("/approve")) {
            out.setHeader("X-Lab-Caller", "business");
        }
        if ("/tasks".equals(path) && in.getHeader("Idempotency-Key") != null) {
            out.setHeader("Idempotency-Key", in.getHeader("Idempotency-Key"));
        }
        if (data != null) {
            out.setEntity(new ByteArrayEntity(data, ContentType.APPLICATION_JSON));
        }
        return out.build();
    }

    ResponseEntity<byte[]> call(HttpServletRequest in, String method, String path, byte[] data)
            throws IOException {
        try (CloseableHttpResponse upstream = http.execute(request(in, method, path, data))) {
            return ResponseEntity.status(upstream.getStatusLine().getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(EntityUtils.toByteArray(upstream.getEntity()));
        }
    }

    void relay(HttpServletRequest in, String path, HttpServletResponse out) throws IOException {
        HttpUriRequest query = request(in, "GET", path, null);
        query.setHeader("Accept", "text/event-stream");
        try (CloseableHttpResponse upstream = streams.execute(query)) {
            int status = upstream.getStatusLine().getStatusCode();
            HttpEntity entity = upstream.getEntity();
            out.setStatus(status);
            out.setHeader("Cache-Control", "no-store");
            if (status != 200) {
                out.setContentType("application/json");
                entity.writeTo(out.getOutputStream());
                return;
            }
            if (!"text/event-stream".equalsIgnoreCase(ContentType.getOrDefault(entity).getMimeType())) {
                out.sendError(502);
                return;
            }
            out.setContentType("text/event-stream;charset=UTF-8");
            ServletOutputStream sink = out.getOutputStream();
            InputStream source = entity.getContent();
            byte[] block = new byte[4096];
            int count;
            while ((count = source.read(block)) != -1) {
                sink.write(block, 0, count);
                sink.flush();
            }
        }
    }

    @PreDestroy
    void close() throws IOException {
        try {
            http.close();
        } finally {
            streams.close();
        }
    }
}
