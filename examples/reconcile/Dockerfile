FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt "psycopg[binary]==3.3.10"
COPY mcp_workshop/ mcp_workshop/
COPY reconcile/ reconcile/
COPY main_reconcile.py verify_reconcile_stack.py ./
RUN mkdir /app/data && chown 10001:10001 /app/data
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "main_reconcile.py"]
