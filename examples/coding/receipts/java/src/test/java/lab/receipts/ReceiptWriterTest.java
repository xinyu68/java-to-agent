package lab.receipts;

import com.fasterxml.jackson.databind.JsonNode;
import org.junit.jupiter.api.Test;

import java.io.InputStream;
import java.util.Arrays;
import java.util.Collections;
import java.util.Scanner;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class ReceiptWriterTest {
    private final ReceiptWriter.Ledger ledger = mock(ReceiptWriter.Ledger.class);

    @Test
    void keepsPairsTogether() {
        when(ledger.find("alice", "J1", "A17")).thenReturn("T-1001");
        when(ledger.find("alice", "J1", "A18")).thenReturn("T-1002");
        JsonNode payload = ReceiptWriter.encode(ledger, "alice", "J1", Arrays.asList("A18", "A17"));
        InputStream sample = getClass().getResourceAsStream("/j1.json");
        try (Scanner scanner = new Scanner(sample, "UTF-8")) {
            assertEquals(scanner.nextLine(), payload.toString());
            assertEquals(false, scanner.hasNextLine());
        }
        assertEquals(2, payload.get("version").intValue());
        JsonNode rows = payload.get("items");
        assertEquals(2, rows.size());
        assertEquals("A18", rows.get(0).get("order_id").textValue());
        assertEquals("T-1002", rows.get(0).get("ticket_id").textValue());
        assertEquals("A17", rows.get(1).get("order_id").textValue());
        assertEquals("T-1001", rows.get(1).get("ticket_id").textValue());
        verify(ledger).find("alice", "J1", "A17");
        verify(ledger).find("alice", "J1", "A18");
    }

    @Test
    void refusesDuplicateOrdersBeforeLookup() {
        assertThrows(IllegalArgumentException.class,
                () -> ReceiptWriter.encode(ledger, "alice", "J1", Arrays.asList("A17", "A17")));
        verifyNoInteractions(ledger);
    }

    @Test
    void missingTicketFailsClosed() {
        assertThrows(IllegalArgumentException.class,
                () -> ReceiptWriter.encode(ledger, "bob", "J1", Collections.singletonList("A17")));
    }
}
