package lab.history;

import javax.validation.constraints.NotNull;
import javax.validation.constraints.Pattern;

/**
 * 教学接口的查询条件，用户身份只从请求头解析
 */
public class HistoryQuery {
    /**
     * 一页最多返回的条数，默认 2，接受不含前导零的十进制数字 1 至 50
     */
    @NotNull
    @Pattern(regexp = "[1-9]|[1-4][0-9]|50")
    private String limit = "2";

    /**
     * 首次查询省略，后续使用上一页的 next_cursor
     */
    @Pattern(regexp = "[0-9a-f]{32}")
    private String cursor;

    public String getLimit() {
        return limit;
    }

    public void setLimit(String limit) {
        this.limit = limit;
    }

    public String getCursor() {
        return cursor;
    }

    public void setCursor(String cursor) {
        this.cursor = cursor;
    }
}
