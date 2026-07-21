#!/bin/bash

# Script para configurar backups automáticos con cron
# Proyecto Puerta Grande

set -e

# Colores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Función para imprimir mensajes
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Verificar que estamos en el directorio correcto
if [ ! -f "docker-compose.yaml" ]; then
    print_error "Este script debe ejecutarse desde el directorio raíz del proyecto"
    exit 1
fi

print_status "Configurando backups automáticos para el proyecto Puerta Grande..."

# Crear directorio de backups si no existe
BACKUP_DIR="./db_backups"
if [ ! -d "$BACKUP_DIR" ]; then
    print_status "Creando directorio de backups: $BACKUP_DIR"
    mkdir -p "$BACKUP_DIR"
fi

# Hacer el script de backup ejecutable
BACKUP_SCRIPT="./scripts/backup_database.py"
if [ -f "$BACKUP_SCRIPT" ]; then
    print_status "Haciendo ejecutable el script de backup..."
    chmod +x "$BACKUP_SCRIPT"
else
    print_error "Script de backup no encontrado: $BACKUP_SCRIPT"
    exit 1
fi

# Crear script wrapper para el backup
WRAPPER_SCRIPT="./scripts/run_backup.sh"
cat > "$WRAPPER_SCRIPT" << 'EOF'
#!/bin/bash

# Wrapper script para ejecutar backup desde cron
# Cambiar al directorio del proyecto
cd "$(dirname "$0")/.."

# Cargar variables de entorno si existe .env
if [ -f ".env" ]; then
    export $(cat .env | grep -v '^#' | xargs)
fi

# Ejecutar backup
python3 scripts/backup_database.py

# Verificar resultado
if [ $? -eq 0 ]; then
    echo "$(date): Backup completado exitosamente" >> logs/backup.log
else
    echo "$(date): Error en backup" >> logs/backup.log
fi
EOF

chmod +x "$WRAPPER_SCRIPT"

# Crear directorio de logs si no existe
if [ ! -d "./logs" ]; then
    print_status "Creando directorio de logs..."
    mkdir -p "./logs"
fi

# Configurar cron job
print_status "Configurando cron job para backups diarios..."

# Crear archivo temporal con el cron job
CRON_TEMP=$(mktemp)

# Obtener la ruta absoluta del script wrapper
ABSOLUTE_PATH=$(realpath "$WRAPPER_SCRIPT")

# Crear el cron job (backup diario a las 2:00 AM)
echo "0 2 * * * $ABSOLUTE_PATH" > "$CRON_TEMP"

# Verificar si el cron job ya existe
if crontab -l 2>/dev/null | grep -q "$ABSOLUTE_PATH"; then
    print_warning "Cron job ya existe. Actualizando..."
    # Remover cron job existente
    crontab -l 2>/dev/null | grep -v "$ABSOLUTE_PATH" | crontab -
fi

# Agregar nuevo cron job
crontab "$CRON_TEMP"

# Limpiar archivo temporal
rm "$CRON_TEMP"

print_status "Cron job configurado exitosamente"
print_status "Backup programado para ejecutarse diariamente a las 2:00 AM"

# Mostrar cron jobs actuales
print_status "Cron jobs actuales:"
crontab -l 2>/dev/null || echo "No hay cron jobs configurados"

# Crear script de prueba
TEST_SCRIPT="./scripts/test_backup.sh"
cat > "$TEST_SCRIPT" << 'EOF'
#!/bin/bash

# Script de prueba para verificar que el backup funciona
echo "Probando backup de base de datos..."

# Ejecutar backup
python3 scripts/backup_database.py --list

echo ""
echo "Para crear un backup de prueba, ejecuta:"
echo "python3 scripts/backup_database.py"
EOF

chmod +x "$TEST_SCRIPT"

print_status "Script de prueba creado: $TEST_SCRIPT"

# Crear script de monitoreo
MONITOR_SCRIPT="./scripts/monitor_backups.sh"
cat > "$MONITOR_SCRIPT" << 'EOF'
#!/bin/bash

# Script para monitorear backups
BACKUP_DIR="./db_backups"
LOG_FILE="./logs/backup.log"

echo "=== MONITOREO DE BACKUPS ==="
echo ""

# Verificar backups recientes
echo "Backups disponibles:"
if [ -d "$BACKUP_DIR" ]; then
    ls -la "$BACKUP_DIR"/*.sql* 2>/dev/null || echo "No hay backups disponibles"
else
    echo "Directorio de backups no existe"
fi

echo ""
echo "Últimas entradas del log:"
if [ -f "$LOG_FILE" ]; then
    tail -10 "$LOG_FILE"
else
    echo "Archivo de log no existe"
fi

echo ""
echo "Estado del cron job:"
crontab -l 2>/dev/null | grep backup || echo "No hay cron jobs de backup"

echo ""
echo "Para más información:"
echo "- Listar backups: python3 scripts/backup_database.py --list"
echo "- Crear backup manual: python3 scripts/backup_database.py"
echo "- Restaurar backup: python3 scripts/backup_database.py --restore <archivo>"
EOF

chmod +x "$MONITOR_SCRIPT"

print_status "Script de monitoreo creado: $MONITOR_SCRIPT"

# Crear documentación
DOC_FILE="./BACKUP_GUIDE.md"
cat > "$DOC_FILE" << 'EOF'
# 🔄 GUÍA DE BACKUPS - PROYECTO PUERTA GRANDE

## Configuración Automática

Los backups se ejecutan automáticamente todos los días a las 2:00 AM.

### Comandos Útiles

#### Listar Backups Disponibles
```bash
python3 scripts/backup_database.py --list
```

#### Crear Backup Manual
```bash
python3 scripts/backup_database.py
```

#### Restaurar Backup
```bash
python3 scripts/backup_database.py --restore db_backups/financial_sentiment_20240101_020000.sql.gz
```

#### Monitorear Backups
```bash
./scripts/monitor_backups.sh
```

#### Probar Configuración
```bash
./scripts/test_backup.sh
```

## Configuración

### Variables de Entorno
- `DB_HOST`: Host de la base de datos
- `DB_PORT`: Puerto de la base de datos
- `DB_NAME`: Nombre de la base de datos
- `DB_USER`: Usuario de la base de datos
- `DB_PASSWORD`: Contraseña de la base de datos
- `BACKUP_DIR`: Directorio para backups (default: ./db_backups)
- `MAX_BACKUPS`: Número máximo de backups a mantener (default: 30)
- `COMPRESS_BACKUPS`: Comprimir backups (default: true)
- `NOTIFY_ON_SUCCESS`: Notificar éxitos (default: true)
- `NOTIFY_ON_FAILURE`: Notificar errores (default: true)

### Características
- ✅ Compresión automática (gzip)
- ✅ Rotación de backups (mantiene últimos 30 días)
- ✅ Logging detallado
- ✅ Notificaciones de éxito/error
- ✅ Timeout de 1 hora
- ✅ Verificación de integridad

## Troubleshooting

### Error: pg_dump no encontrado
```bash
# Instalar PostgreSQL client
sudo apt-get install postgresql-client
```

### Error: Permisos denegados
```bash
# Verificar permisos del script
chmod +x scripts/backup_database.py
```

### Error: Conexión a base de datos
```bash
# Verificar variables de entorno
cat .env | grep DB_
```

### Verificar Cron Jobs
```bash
# Listar cron jobs
crontab -l

# Editar cron jobs
crontab -e
```
EOF

print_status "Documentación creada: $DOC_FILE"

print_status "✅ Configuración de backups completada"
print_status ""
print_status "Resumen:"
print_status "- Backup automático configurado para 2:00 AM diariamente"
print_status "- Scripts de utilidad creados"
print_status "- Documentación disponible en BACKUP_GUIDE.md"
print_status ""
print_status "Próximos pasos:"
print_status "1. Verificar que las variables de entorno están configuradas"
print_status "2. Probar el backup: ./scripts/test_backup.sh"
print_status "3. Monitorear: ./scripts/monitor_backups.sh" 