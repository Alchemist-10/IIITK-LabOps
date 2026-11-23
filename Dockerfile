FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LABOPS_ROOT=/app
COPY pyproject.toml ./
COPY uv.lock ./
COPY src ./src
RUN pip install --no-cache-dir uv && uv sync --frozen --extra cloud --no-editable --no-dev
COPY web ./web
COPY examples ./examples
RUN useradd --uid 10001 --create-home labops && mkdir -p /app/var && chown -R labops:labops /app/var
USER labops
EXPOSE 8080
CMD ["/app/.venv/bin/uvicorn", "labops.main:app", "--host", "0.0.0.0", "--port", "8080"]
