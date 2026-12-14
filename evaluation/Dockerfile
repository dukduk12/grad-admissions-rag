FROM python:3.12-slim
WORKDIR /app
COPY evaluation/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY evaluation /app/evaluation
ENTRYPOINT ["python", "-m", "evaluation.run"]
