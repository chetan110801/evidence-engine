# The API as a container: the same one on the laptop and on Cloud Run.
#
#   docker build -t evidence-engine .
#   docker run --rm -p 8080:8080 --env-file .env evidence-engine

# First stage: build the environment. uv and its caches stay behind here.
FROM python:3.14-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/app UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /build
# The libraries change seldom and our code often: two layers, so most builds repeat only the last.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md LICENSE ./
COPY src src
RUN uv sync --locked --no-dev --no-editable

# Second stage: what runs.
FROM python:3.14-slim-trixie
COPY --from=build /app /app
ENV PATH=/app/bin:$PATH PYTHONUNBUFFERED=1 APP_ENV=prod
# Not root: whoever breaks into the app is a user who may write almost nowhere.
USER 65534
EXPOSE 8080
# No access log: it would hold the visitors' IP addresses.
CMD ["sh", "-c", "exec uvicorn --factory evidence_engine.api:create_app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
