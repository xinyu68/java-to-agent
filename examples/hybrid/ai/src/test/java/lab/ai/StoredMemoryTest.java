package lab.ai;

import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.MessageChatMemoryAdvisor;
import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.ai.chat.memory.ChatMemoryRepository;
import org.springframework.ai.chat.memory.MessageWindowChatMemory;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.Message;
import org.springframework.ai.chat.messages.UserMessage;

import static org.junit.jupiter.api.Assertions.*;

class StoredMemoryTest {
    @Test
    void reconnect(@TempDir Path folder) throws SQLException {
        var path = folder.resolve("messages");
        try (var first = new TextWindow(path)) {
            assertEquals("1", ask(create(first), "alice", "A17"));
        }
        try (var second = new TextWindow(path)) {
            var fresh = create(second);
            String a = ask(fresh, "alice", "刚才哪一单？");
            String b = ask(fresh, "bob", "刚才哪一单？");
            assertEquals("2", a);
            assertEquals("1", b);
            assertEquals("A17", second.findByConversationId("alice:1").getFirst().getText());
            assertEquals(2, second.findConversationIds().size());
            System.out.println("重连后 甲 " + a + " 乙 " + b);
        }
        assertEquals("1", ask(create(null), "alice", "A17"));
        String lost = ask(create(null), "alice", "刚才哪一单？");
        assertEquals("1", lost);
        System.out.println("新内存 甲 " + lost);
    }

    ChatClient create(ChatMemoryRepository repository) {
        var window = MessageWindowChatMemory.builder().maxMessages(4);
        if (repository != null) {
            window.chatMemoryRepository(repository);
        }
        return ChatClient.builder(p -> ReplayModel.reply(String.valueOf(p.getUserMessages().size())))
                .defaultAdvisors(MessageChatMemoryAdvisor.builder(window.build()).build()).build();
    }

    String ask(ChatClient client, String principal, String text) {
        String key = principal + ":1";
        return client.prompt().advisors(a -> a.param(ChatMemory.CONVERSATION_ID, key))
                .user(text).call().content();
    }

    /**
     * 仅演示单线程下用户和助手的纯文本窗口，保存时整体替换同一会话的快照
     */
    static final class TextWindow implements ChatMemoryRepository, AutoCloseable {
        private final Connection db;

        TextWindow(Path file) throws SQLException {
            db = DriverManager.getConnection("jdbc:h2:file:" + file.toAbsolutePath());
            try (var sql = db.createStatement()) {
                sql.execute("""
                        create table if not exists history (
                            session_key varchar, pos int, speaker varchar, body varchar,
                            primary key (session_key, pos))
                        """);
            }
        }

        public List<String> findConversationIds() {
            var keys = new ArrayList<String>();
            try (var q = db.createStatement();
                 var rows = q.executeQuery("select distinct session_key from history")) {
                while (rows.next()) {
                    keys.add(rows.getString(1));
                }
                return keys;
            } catch (SQLException ex) {
                throw new IllegalStateException(ex);
            }
        }

        public List<Message> findByConversationId(String key) {
            var items = new ArrayList<Message>();
            try (var q = db.prepareStatement(
                    "select speaker, body from history where session_key=? order by pos")) {
                q.setString(1, key);
                try (var rows = q.executeQuery()) {
                    while (rows.next()) {
                        String text = rows.getString(2);
                        items.add(switch (rows.getString(1)) {
                            case "USER" -> new UserMessage(text);
                            case "ASSISTANT" -> new AssistantMessage(text);
                            default -> throw new IllegalStateException("unexpected_role");
                        });
                    }
                }
                return items;
            } catch (SQLException ex) {
                throw new IllegalStateException(ex);
            }
        }

        public void saveAll(String key, List<Message> messages) {
            try {
                db.setAutoCommit(false);
                try (var insert = db.prepareStatement("insert into history values (?,?,?,?)")) {
                    deleteByConversationId(key);
                    int i = 0;
                    for (Message message : messages) {
                        if (!(message instanceof UserMessage || message instanceof AssistantMessage)) {
                            throw new IllegalArgumentException("unexpected_role");
                        }
                        insert.setString(1, key);
                        insert.setInt(2, i++);
                        insert.setString(3, message.getMessageType().name());
                        insert.setString(4, message.getText());
                        insert.addBatch();
                    }
                    insert.executeBatch();
                    db.commit();
                } catch (RuntimeException | SQLException ex) {
                    db.rollback();
                    throw ex;
                } finally {
                    db.setAutoCommit(true);
                }
            } catch (SQLException ex) {
                throw new IllegalStateException(ex);
            }
        }

        public void deleteByConversationId(String key) {
            try (var delete = db.prepareStatement("delete from history where session_key=?")) {
                delete.setString(1, key);
                delete.executeUpdate();
            } catch (SQLException ex) {
                throw new IllegalStateException(ex);
            }
        }

        public void close() throws SQLException {
            db.close();
        }
    }
}
