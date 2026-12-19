FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY agent/ agent/
COPY rag/ rag/
COPY multi_case/ multi_case/
COPY mcp_workshop/ mcp_workshop/
COPY production/ production/
COPY hybrid/*.py hybrid/
COPY main_hybrid.py verify_hybrid.py ./
RUN mkdir /app/data && chown 10001:10001 /app/data
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["python", "main_hybrid.py"]
