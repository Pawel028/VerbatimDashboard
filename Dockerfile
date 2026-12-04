FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VOC_CONFIG_DIR=/app/config
COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY migrations ./migrations
RUN pip install --no-cache-dir ".[llm,postgres]"
RUN useradd -m voc && mkdir -p /app/data && chown voc /app/data
USER voc
EXPOSE 8000 8050
CMD ["voc", "api", "--host", "0.0.0.0"]
