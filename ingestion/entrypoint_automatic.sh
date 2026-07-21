#!/bin/bash

echo "🚀 Iniciando sistema de ingesta automática - Puerta Grande"
echo "⏰ $(date)"

# Esperar a que la base de datos esté lista
echo "🔍 Esperando a que la base de datos esté lista..."
while ! python -c "import psycopg2; psycopg2.connect(host='$PG_HOST', database='$PG_DB', user='$PG_USER', password='$PG_PASSWORD', port='$PG_PORT')" 2>/dev/null; do
  echo "⏳ Base de datos no disponible, esperando..."
  sleep 5
done

echo "✅ Base de datos disponible"

# Ejecutar ingesta inicial
echo "🔄 Ejecutando ingesta inicial..."
python automatic_ingestion.py once

# Iniciar ingesta programada
echo "⏰ Iniciando ingesta programada (cada hora)..."
python automatic_ingestion.py schedule
