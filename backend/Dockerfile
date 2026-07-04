FROM python:3.12-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

COPY pyproject.toml uv.lock /app/

RUN uv sync --frozen --no-dev --no-install-project

RUN useradd -m -u 1000 user

RUN chown -R user /app

USER user

COPY --chown=user alembic.ini /app/

COPY --chown=user src /app/src

RUN uv sync --frozen --no-dev

EXPOSE 7860

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "gunicorn", "src.app:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "2", "-b", "0.0.0.0:7860", "--timeout", "600", "--keep-alive", "120"]
