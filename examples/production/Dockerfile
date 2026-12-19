FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
COPY production/requirements.txt production/
RUN python -m pip install --no-cache-dir -r production/requirements.txt
COPY agent/ agent/
COPY rag/ rag/
COPY multi_case/ multi_case/
COPY mcp_workshop/ mcp_workshop/
COPY production/ production/
COPY main_production.py verify_stack.py ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
CMD ["python", "main_production.py"]
