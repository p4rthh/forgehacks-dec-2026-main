# The SameDeal check service (api/). See "Hosting" in api/README.md.
FROM python:3.12.14-slim-bookworm

# Inside a container the service must listen on every interface. A host's own PORT replaces this one.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8766

WORKDIR /app
COPY api/requirements-deploy.txt ./api/
RUN pip install --no-cache-dir --only-binary=:all: -r api/requirements-deploy.txt
RUN useradd --system --uid 10001 --no-create-home samedeal

COPY agent ./agent
COPY api ./api
COPY engine ./engine
COPY reader ./reader
# Invented documents only: fixture mode replays them, and the optional cache accepts only them.
COPY testset/cases ./testset/cases
COPY testset/promises ./testset/promises

# The one folder the service may write to, for SAMEDEAL_CACHE_READINGS=1.
RUN mkdir -p api/.readings-cache && chown samedeal api/.readings-cache

USER samedeal
EXPOSE 8766
STOPSIGNAL SIGINT
CMD ["python", "-m", "api.check_server"]
