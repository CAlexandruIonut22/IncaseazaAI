FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home web
COPY --chown=web:web . .
RUN mkdir -p /app/staticfiles && chown web:web /app/staticfiles
USER web
CMD ["sh","-c","python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec waitress-serve --listen=0.0.0.0:8000 --max-request-body-size=6291456 config.wsgi:application"]
