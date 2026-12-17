def windows(text, size, overlap):
    if not 0 <= overlap < size:
        raise ValueError("窗口和重叠不合法")
    for start in range(0, len(text), size - overlap):
        part = text[start:start + size]
        yield start, part
        if start + size >= len(text):
            break


for offset, chunk in windows("ABCDEFGHIJKL", 6, 2):
    print(offset, chunk)
