FROM python:3.13-slim-bookworm

WORKDIR /app

RUN useradd --create-home --uid 10001 app

COPY --chmod=0644 requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt

COPY --chown=app:app --chmod=0644 app.py listing_models.py mock_listings.json ./

USER app

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--root-path", "/api", "--proxy-headers", "--forwarded-allow-ips", "*"]
