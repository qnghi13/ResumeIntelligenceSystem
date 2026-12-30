FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The embedding model lives outside /app, which the documented command covers with a mount
ENV RIS_MODEL_DIR=/opt/models ORT_DISABLE_TELEMETRY=1
COPY ris/model_files.py /tmp/model_files.py
RUN python /tmp/model_files.py e5-small && chmod -R a+rX /opt/models

COPY . .

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "run.py"]
