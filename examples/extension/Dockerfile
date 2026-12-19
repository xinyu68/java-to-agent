FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
COPY production/requirements.txt production/
RUN python -m pip install --no-cache-dir -r production/requirements.txt
COPY extension/ extension/
COPY verify_extension.py verify_extension_pg.py try_async_orm.py try_migrations.py ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
