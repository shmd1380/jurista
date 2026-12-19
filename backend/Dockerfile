FROM python:3.11-slim

WORKDIR /srv
COPY pyproject.toml ./
COPY jurista ./jurista
RUN pip install --no-cache-dir .

EXPOSE 8000
CMD ["uvicorn", "jurista.main:app", "--host", "0.0.0.0", "--port", "8000"]
