FROM python:3.12-slim
LABEL org.opencontainers.image.version="1.1"
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py accounts.py cpu_limits.py scraper.py metadata.py preferences.py png_metadata.py duplicates.py backup.py moving.py ./
COPY static ./static
COPY extension ./extension
COPY LANLU-LICENSE.txt ./
ENV PHOTO_DIR=/photos DATA_DIR=/data PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "app.py"]
