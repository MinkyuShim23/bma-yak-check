FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src YAK_DB=/app/data/dur.sqlite PORT=8000
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY data/dur.sqlite ./data/dur.sqlite
EXPOSE 8000
CMD ["python", "-m", "yak_check.server"]
