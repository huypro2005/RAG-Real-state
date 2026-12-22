FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# Kaggle 2.2.5 import six nhưng chưa khai báo dependency.
RUN pip install kaggle==2.2.5 six==1.17.0

COPY src/notebook/kaggle/embedding_server.ipynb src/notebook/kaggle/start_embedding_server.py src/notebook/kaggle/
