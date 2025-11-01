#!/bin/sh

echo "✅ Uruchamiam migracje"
python manage.py migrate --noinput

echo "✅ Zbieram statyczne pliki"
python manage.py collectstatic --noinput

echo "🚀 Startuję serwer Django"
exec "$@"