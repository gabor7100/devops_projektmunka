ARG PYTHON_BASE=python:3.12-alpine3.24
FROM ${PYTHON_BASE}
RUN apk update && apk upgrade && rm -rf /var/cache/apk/*
ARG APP_VERSION=0.1.0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_VERSION=${APP_VERSION}
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade \
      "pip==26.3" "setuptools==78.1.1" \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && pip check \
    && addgroup -S -g 10001 student \
    && adduser -S -D -H -u 10001 -G student student
COPY turanyom ./turanyom
COPY scripts ./scripts
COPY samples ./samples
USER 10001:10001
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "--timeout", "30", "--worker-tmp-dir", "/tmp", "turanyom.web:create_app()"]
