FROM node:26.15.1-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS web
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend .
RUN npm run build
FROM python:3.15.3-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
WORKDIR /oq
ENV PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 DATABASE_URL=sqlite:////state/demo.sqlite
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && mkdir /state && chown 10001 /state
COPY backend backend
COPY data data
COPY experiments/reports experiments/reports
COPY --from=web /src/dist frontend/dist
USER 10001
EXPOSE 8017
CMD ["python","-m","uvicorn","backend.app.api:app","--host","0.0.0.0","--port","8017","--no-access-log","--ws-max-size","2048","--timeout-graceful-shutdown","5"]
