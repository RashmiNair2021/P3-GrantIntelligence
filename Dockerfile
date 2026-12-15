FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 P3_ENVIRONMENT=production P3_DEMO_MODE=false P3_WHISPER_MODEL=tiny
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-voice.txt ./
RUN pip install --no-cache-dir -r requirements-voice.txt
COPY . .
RUN useradd -m -u 10001 p3 && mkdir -p data documents logs && chown -R p3:p3 /app
USER p3
EXPOSE 8501
CMD ["python","-m","streamlit","run","app.py","--server.address=0.0.0.0","--server.port=8501"]
