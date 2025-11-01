FROM python:3.12

WORKDIR /app

# requirements.txt musi być w tym samym katalogu co Dockerfile albo w podkatalogu
COPY requirements.txt ./

RUN apt-get update && \
    apt-get install -y ghostscript nodejs npm && \
    npm install -g concurrently && \
    rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir -r requirements.txt && \
    apt-get install -y \
        libpangocairo-1.0-0 \
        libcairo2 \
        libgdk-pixbuf-2.0-0 \
        libffi-dev \
        libpangoft2-1.0-0

# kopiujemy cały backend (kod źródłowy)
COPY . .

# entrypoint
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000 8001

ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8001"]
