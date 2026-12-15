FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models
WORKDIR /app
RUN pip install --no-cache-dir torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
COPY reranker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY reranker ./reranker
CMD ["uvicorn", "reranker.service:app", "--host", "0.0.0.0", "--port", "8001"]
