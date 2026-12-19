package lab.business;

import java.io.IOException;
import java.util.Collections;
import java.util.UUID;
import javax.servlet.FilterChain;
import javax.servlet.ServletException;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * 两个公开课堂口令只用于切换合成身份，不能用于真实鉴权
 */
@Component
public class ClassroomFilter extends OncePerRequestFilter {
    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String key = req.getHeader("X-Demo-Key");
        String bearer = req.getHeader("Authorization");
        int credentials = Collections.list(req.getHeaders("Authorization")).size()
                + Collections.list(req.getHeaders("X-Demo-Key")).size();
        if (bearer != null && bearer.startsWith("Bearer ")) {
            key = bearer.substring(7);
        }
        if (credentials != 1 || !("demo-a".equals(key) || "demo-b".equals(key))) {
            res.sendError(401);
            return;
        }
        req.setAttribute("owner", "demo-a".equals(key) ? "alice" : "bob");
        req.setAttribute("demoKey", key);
        String parent = req.getHeader("traceparent");
        if (parent == null || !parent.matches("00-(?!0{32})[a-f0-9]{32}-(?!0{16})[a-f0-9]{16}-[a-f0-9]{2}")) {
            String traceId = UUID.randomUUID().toString().replace("-", "");
            String spanId = UUID.randomUUID().toString().replace("-", "").substring(0, 16);
            parent = "00-" + traceId + "-" + spanId + "-01";
        }
        req.setAttribute("traceparent", parent);
        res.setHeader("X-Trace-Id", parent.substring(3, 35));
        chain.doFilter(req, res);
    }
}
