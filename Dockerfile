ARG PYTHON_BASE=python:3.12-slim
FROM ${PYTHON_BASE}
ARG APP_VERSION=0.1.0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_VERSION=${APP_VERSION}
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check \
    && groupadd --gid 10001 student && useradd --uid 10001 --gid 10001 --no-create-home student
COPY turanyom ./turanyom
COPY scripts ./scripts
COPY samples ./samples
USER 10001:10001
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "--timeout", "30", "--worker-tmp-dir", "/tmp", "turanyom.web:create_app()"]
