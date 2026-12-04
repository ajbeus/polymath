# Build context is the repo root (see docker-compose.yml).
FROM python:3.12-slim
WORKDIR /srv/backend

# CPU-only PyTorch first: the default Linux wheel pulls gigabytes of GPU libraries.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Put the embedding model in the image so the container works offline.
ENV HF_HOME=/opt/models
RUN python -c "from transformers import AutoModel, AutoTokenizer as T; m='BAAI/bge-small-en-v1.5'; T.from_pretrained(m); AutoModel.from_pretrained(m)"
RUN python -c "from transformers import AutoModelForSequenceClassification as M, AutoTokenizer as T; m='BAAI/bge-reranker-base'; T.from_pretrained(m); M.from_pretrained(m)"
ENV HF_HUB_OFFLINE=1

COPY backend/app app
COPY lenses ../lenses
EXPOSE 8765
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
