FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY shelf/ shelf/
COPY main.py .
ENV SHELF_DATABASE=/data/shelf.sqlite3
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
