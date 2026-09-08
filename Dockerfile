FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/

RUN PIP_DISABLE_PIP_VERSION_CHECK=1 \
    pip install --no-cache-dir --prefer-binary -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8000", "--server.headless=true"]
