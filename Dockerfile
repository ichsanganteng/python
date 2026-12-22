# VoiceJob AI - image deployment (Hugging Face Spaces Docker SDK, Railway, Fly.io, Render, atau VPS).
# CPU-only. Model Whisper "small" (±460 MB) diunduh saat build agar startup tidak menunggu unduhan.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    VOICEJOB_DB_PATH=/app/data/voicejob.db \
    VOICEJOB_WHISPER_MODEL=small \
    VOICEJOB_WHISPER_DEVICE=cpu \
    VOICEJOB_WHISPER_COMPUTE=int8

# ffmpeg opsional (dekode audio memakai PyAV bawaan faster-whisper); libgomp dibutuhkan ctranslate2/onnxruntime.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces menjalankan container sebagai user 1000; folder kerja harus dapat ditulis olehnya.
RUN useradd -m -u 1000 appuser
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser . .
RUN mkdir -p data models logs backups && chown -R appuser:appuser /app
USER appuser

# Unduh model Whisper ke models/ pada saat build (dipakai ulang di setiap start).
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='models')"
# Inisialisasi skema database bila belum ada (database contoh di data/ tetap dipakai bila tersedia).
RUN python scripts/init_db.py

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fsS http://localhost:${PORT}/_stcore/health || exit 1

CMD ["sh", "-c", "python scripts/db_sync.py restore --quiet; streamlit run app/main.py --server.port ${PORT} --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false"]
