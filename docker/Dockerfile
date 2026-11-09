FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 COMPARSA_DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY comparsa ./comparsa
COPY config ./config
COPY examples ./examples
RUN useradd -m comparsa && mkdir -p /data && chown comparsa /data
USER comparsa
VOLUME ["/data"]
EXPOSE 7860
CMD ["python", "-m", "comparsa", "ui", "--host", "0.0.0.0", "--port", "7860"]
