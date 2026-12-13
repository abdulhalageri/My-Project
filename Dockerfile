FROM python:3.13.15-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app

# Linux runtime dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        libglib2.0-0 \
        libgomp1 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check

# Create non-root application user
RUN groupadd --system appuser \
    && useradd --system --gid appuser --create-home appuser

# Copy application source
COPY --chown=appuser:appuser . .

# Verify the original AI proctoring model
RUN python -c "import cv2; net = cv2.dnn.readNetFromONNX('/app/ai_models/yolov8n.onnx'); assert not net.empty(); print('PASS: Production ONNX model loaded')"


# Prepare writable application directories
RUN mkdir -p /app/media /app/staticfiles \
    && chown -R appuser:appuser /app/media /app/staticfiles

USER appuser

EXPOSE 10000

CMD ["sh", "-c", "python manage.py collectstatic --noinput && exec gunicorn portal_ui.wsgi:application --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 2 --timeout 240 --access-logfile - --error-logfile -"]
