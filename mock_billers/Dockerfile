# One image for the three mock billers. docker-compose chooses which one to run.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mock_billers ./mock_billers

CMD ["uvicorn", "mock_billers.electroco:app", "--host", "0.0.0.0", "--port", "9001"]
