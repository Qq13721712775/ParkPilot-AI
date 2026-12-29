FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HAYSTACK_TELEMETRY_ENABLED=false ANONYMIZED_TELEMETRY=false OMP_NUM_THREADS=1 \
    HF_HOME=/cache/huggingface EP_CHROMA=/cache/chroma PARKPILOT_ROOT=/park
WORKDIR /park/06_Application/rag
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu && \
    pip install --no-cache-dir -r requirements.txt && pip check
COPY *.py *.csv *.psv *.txt examples.json ./
COPY knowledge_base/ knowledge_base/
COPY visitor/ visitor/
EXPOSE 8003
CMD ["sh","-c","python index_park.py && exec python -m uvicorn api:app --host 0.0.0.0 --port 8003 --no-access-log"]
