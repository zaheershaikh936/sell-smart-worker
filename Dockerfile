FROM python:3.13-slim
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
# Playwright's bundled Node needs libatomic1, which the slim image lacks.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium
COPY app app
RUN useradd --system --create-home appuser
USER appuser
EXPOSE 5000
# Hosts such as Vercel choose the port through PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-5000}"]
