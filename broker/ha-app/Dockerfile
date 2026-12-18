FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 mosquitto openssl && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir amqtt==0.12.2
COPY zendure_auth.py bootstrap.py run.sh broker.yml.example mosquitto.conf.example /app/
ENV PYTHONPATH=/app
WORKDIR /data
CMD ["bash", "/app/run.sh"]
