FROM python:3.13-slim-bookworm AS base

WORKDIR /app

RUN useradd --create-home --uid 10001 app

COPY --chmod=0644 requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt

COPY --chown=app:app --chmod=0644 app.py database.py listing_models.py listing_orm.py listing_image_orm.py listing_logistics_orm.py user_orm.py region_orm.py mock_listings.json ./
COPY --chown=app:app --chmod=0644 alembic.ini ./alembic.ini
COPY --chown=app:app migrations ./migrations

USER app

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--root-path", "/api", "--proxy-headers", "--forwarded-allow-ips", "*"]

FROM base AS development

USER root

COPY --chmod=0644 requirements-dev.txt ./requirements-dev.txt
RUN pip install --no-cache-dir --requirement requirements-dev.txt

USER app

# The default target stays suitable for remote deployment.
FROM base AS production
