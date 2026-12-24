FROM python:3.13-slim

# Log hien ngay tung dong thay vi don den cuoi job
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY scraper.py uploader.py main.py ./

# Khong chay bang root; job chi can quyen ghi vao data/
RUN useradd --no-create-home app && install -d -o app data
USER app

CMD ["python", "main.py"]
