FROM python:3.12-slim
WORKDIR /app

RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

COPY arxiv_assistant ./arxiv_assistant

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "arxiv_assistant.api:app", "--host", "0.0.0.0", "--port", "8000"]