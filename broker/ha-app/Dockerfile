FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends mosquitto && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir amqtt==0.12.2
COPY zendure_auth.py run.sh /app/
ENV PYTHONPATH=/app
WORKDIR /data
CMD ["bash", "/app/run.sh"]
