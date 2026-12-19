package lab;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 只读取课堂快照。请求范围由固定的合成身份决定，不接受外部租户参数
 */
public final class LedgerService {
    private static final Pattern ROUTE =
            Pattern.compile("/(account|business|orders)/([A-Z0-9][A-Z0-9_-]{0,39})");
    private static final Pattern TIME = Pattern.compile("at=((?:[01][0-9]|2[0-3]):[0-5][0-9])");

    private static void send(HttpExchange exchange, int code, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "text/csv; charset=utf-8");
        exchange.getResponseHeaders().set("Cache-Control", "no-store");
        exchange.sendResponseHeaders(code, bytes.length);
        try (OutputStream output = exchange.getResponseBody()) {
            output.write(bytes);
        }
    }

    // region select
    private static String select(List<String> lines, String side, String order, String at) {
        StringBuilder result = new StringBuilder(lines.get(1)).append('\n');
        for (int i = 2; i < lines.size(); i++) {
            String[] row = lines.get(i).split(",", -1);
            if (row.length != 6) {
                throw new IllegalArgumentException("invalid snapshot");
            }
            if (order.equals(row[0]) && ("orders".equals(side) || side.equals(row[1]))
                    && row[5].compareTo(at) <= 0) {
                result.append(lines.get(i)).append('\n');
            }
        }
        return result.toString();
    }
    // endregion select

    private static void query(HttpExchange exchange, Path file) throws IOException {
        if (!"GET".equals(exchange.getRequestMethod())) {
            send(exchange, 405, "read only");
            return;
        }
        if (!"demo-a".equals(exchange.getRequestHeaders().getFirst("X-Demo-Key"))) {
            send(exchange, 403, "no access");
            return;
        }
        Matcher route = ROUTE.matcher(exchange.getRequestURI().getRawPath());
        Matcher time = TIME.matcher(String.valueOf(exchange.getRequestURI().getQuery()));
        if (!route.matches() || !time.matches()) {
            send(exchange, 400, "invalid query");
            return;
        }
        String trace = exchange.getRequestHeaders().getFirst("traceparent");
        if (trace != null && trace.matches("00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}")) {
            System.out.println("read trace=" + trace.substring(3, 35));
            exchange.getResponseHeaders().set("X-Trace-Id", trace.substring(3, 35));
        }
        List<String> lines;
        try {
            lines = Files.readAllLines(file, StandardCharsets.UTF_8);
        } catch (IOException unavailable) {
            send(exchange, 503, "snapshot unavailable");
            return;
        }
        if (lines.size() < 2 || !lines.get(0).equals(exchange.getRequestHeaders().getFirst("X-Snapshot"))) {
            send(exchange, 409, "snapshot changed");
            return;
        }
        send(exchange, 200, select(lines, route.group(1), route.group(2), time.group(1)));
    }

    public static void main(String[] args) throws IOException {
        String host = System.getenv().getOrDefault("RECON_HOST", "127.0.0.1");
        int port = Integer.parseInt(System.getenv().getOrDefault("RECON_JAVA_PORT", "8023"));
        Path file = Paths.get(System.getenv().getOrDefault("RECON_SNAPSHOT", "../../data/reconcile.csv"));
        HttpServer server = HttpServer.create(new InetSocketAddress(host, port), 16);
        server.createContext("/", exchange -> query(exchange, file));
        server.createContext("/health", exchange -> send(exchange, 200, "ready"));
        server.setExecutor(Executors.newFixedThreadPool(4));
        server.start();
        System.out.println("LedgerService " + host + ":" + server.getAddress().getPort());
    }
}
