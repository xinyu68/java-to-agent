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
import java.time.DateTimeException;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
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
    private static final Pattern TIME = Pattern.compile("(?:[01][0-9]|2[0-3]):[0-5][0-9]");
    private static final String HEADER = "order_id,side,tx_id,cents,occurred,visible";

    private static void send(HttpExchange exchange, int code, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "text/csv; charset=utf-8");
        exchange.getResponseHeaders().set("Cache-Control", "no-store");
        exchange.sendResponseHeaders(code, bytes.length);
        try (OutputStream output = exchange.getResponseBody()) {
            output.write(bytes);
        }
    }

    // region instant
    private static Instant instant(String text) {
        if (!text.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
                || text.startsWith("0000")) {
            throw new IllegalArgumentException("expected UTC timestamp");
        }
        return LocalDateTime.parse(text.substring(0, 19)).toInstant(ZoneOffset.UTC);
    }

    private static boolean visible(String[] row, Instant cutoff) {
        Instant occurred = instant(row[4]);
        Instant firstSeen = instant(row[5]);
        if (firstSeen.isBefore(occurred)) {
            throw new IllegalArgumentException("invalid visibility");
        }
        return !firstSeen.isAfter(cutoff);
    }
    // endregion instant

    // region select
    private static String select(List<String> lines, String side, String order, String at,
                                 Instant cutoff) {
        StringBuilder result = new StringBuilder(lines.get(1)).append('\n');
        for (int i = 2; i < lines.size(); i++) {
            String[] row = lines.get(i).split(",", -1);
            if (row.length != 6) {
                throw new IllegalArgumentException("invalid snapshot");
            }
            if (cutoff == null && (!TIME.matcher(row[4]).matches()
                    || !TIME.matcher(row[5]).matches() || row[4].compareTo(row[5]) > 0)) {
                throw new IllegalArgumentException("invalid same-day time");
            }
            boolean known = cutoff == null ? row[5].compareTo(at) <= 0 : visible(row, cutoff);
            if (known && order.equals(row[0]) && ("orders".equals(side) || side.equals(row[1]))) {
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
        String path = exchange.getRequestURI().getRawPath();
        boolean dated = path.startsWith("/v2/");
        Matcher route = ROUTE.matcher(dated ? path.substring(3) : path);
        String query = String.valueOf(exchange.getRequestURI().getQuery());
        String at = query.startsWith("at=") ? query.substring(3) : "";
        if (!route.matches() || (!dated && !TIME.matcher(at).matches())) {
            send(exchange, 400, "invalid query");
            return;
        }
        Instant cutoff;
        try {
            cutoff = dated ? instant(at) : null;
        } catch (IllegalArgumentException | DateTimeException ex) {
            send(exchange, 400, "invalid UTC query");
            return;
        }
        String taskId = exchange.getRequestHeaders().getFirst("X-Investigation-Id");
        if (taskId != null && taskId.matches("[0-9a-f]{32}")) {
            exchange.getResponseHeaders().set("X-Investigation-Id", taskId);
            System.out.println("read task=" + taskId);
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
        if (lines.size() < 2 || dated != lines.get(0).startsWith("v2:")
                || !lines.get(0).equals(exchange.getRequestHeaders().getFirst("X-Snapshot"))) {
            send(exchange, 409, "snapshot changed");
            return;
        }
        if (!HEADER.equals(lines.get(1))) {
            send(exchange, 503, "invalid header");
            return;
        }
        try {
            send(exchange, 200, select(lines, route.group(1), route.group(2), at, cutoff));
        } catch (IllegalArgumentException | DateTimeException ex) {
            send(exchange, 503, "invalid snapshot");
        }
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
