FROM python:3.11.9-slim

WORKDIR /app

COPY pyproject.toml ./
COPY controller ./controller
COPY backend ./backend
COPY dashboard/public/yerevan_network.geojson /app/network/yerevan_network.geojson

RUN pip install --no-cache-dir ".[backend]"

ENV PYTHONPATH=/app/backend/src
ENV VYRO_NETWORK_GEOJSON=/app/network/yerevan_network.geojson

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "vyro_backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
