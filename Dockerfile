FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr curl fonts-dejavu-core libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV P3_DATA=/data HF_HOME=/models
EXPOSE 8501
CMD ["streamlit","run","app.py","--server.address=0.0.0.0"]
