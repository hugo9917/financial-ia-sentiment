#!/usr/bin/env python3
"""
Script de backup automático para la base de datos del sistema Puerta Grande.
"""

import os
import sys
import subprocess
import logging
import gzip
import shutil
from datetime import datetime, timedelta
from pathlib import Path
import psycopg2
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel

console = Console()

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('backup.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuración
BACKUP_DIR = Path("backups")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "financial_sentiment")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "password")

# Configuración de retención
MAX_BACKUPS = 30  # Mantener últimos 30 backups
COMPRESS_BACKUPS = True


def create_backup_directory():
    """Crear directorio de backup si no existe."""
    try:
        BACKUP_DIR.mkdir(exist_ok=True)
        console.print(f"✅ Directorio de backup creado: {BACKUP_DIR}")
    except Exception as e:
        console.print(f"❌ Error creando directorio de backup: {e}")
        raise


def test_database_connection():
    """Probar conexión a la base de datos."""
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        conn.close()
        console.print("✅ Conexión a base de datos exitosa")
        return True
    except Exception as e:
        console.print(f"❌ Error conectando a la base de datos: {e}")
        return False


def create_backup():
    """Crear backup de la base de datos."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"puerta_grande_backup_{timestamp}.sql"
    backup_path = BACKUP_DIR / backup_filename
    
    try:
        console.print(f"🔄 Creando backup: {backup_filename}")
        
        # Comando pg_dump
        cmd = [
            "pg_dump",
            f"--host={DB_HOST}",
            f"--port={DB_PORT}",
            f"--username={DB_USER}",
            f"--dbname={DB_NAME}",
            "--verbose",
            "--clean",
            "--no-owner",
            "--no-privileges"
        ]
        
        # Variables de entorno para pg_dump
        env = os.environ.copy()
        env["PGPASSWORD"] = DB_PASSWORD
        
        # Ejecutar backup
        with open(backup_path, 'w') as f:
            result = subprocess.run(
                cmd,
                env=env,
                stdout=f,
                stderr=subprocess.PIPE,
                text=True
            )
        
        if result.returncode == 0:
            console.print(f"✅ Backup creado exitosamente: {backup_path}")
            
            # Comprimir backup si está habilitado
            if COMPRESS_BACKUPS:
                compress_backup(backup_path)
            
            return backup_path
        else:
            console.print(f"❌ Error en backup: {result.stderr}")
            return None
            
    except Exception as e:
        console.print(f"❌ Error creando backup: {e}")
        return None


def compress_backup(backup_path: Path):
    """Comprimir archivo de backup."""
    try:
        compressed_path = backup_path.with_suffix('.sql.gz')
        
        with open(backup_path, 'rb') as f_in:
            with gzip.open(compressed_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        
        # Eliminar archivo original
        backup_path.unlink()
        
        console.print(f"✅ Backup comprimido: {compressed_path}")
        return compressed_path
        
    except Exception as e:
        console.print(f"❌ Error comprimiendo backup: {e}")
        return backup_path


def cleanup_old_backups():
    """Limpiar backups antiguos."""
    try:
        # Obtener todos los archivos de backup
        backup_files = []
        for ext in ['*.sql', '*.sql.gz']:
            backup_files.extend(BACKUP_DIR.glob(ext))
        
        # Ordenar por fecha de modificación
        backup_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        
        # Eliminar backups antiguos
        if len(backup_files) > MAX_BACKUPS:
            files_to_delete = backup_files[MAX_BACKUPS:]
            
            for file_path in files_to_delete:
                try:
                    file_path.unlink()
                    console.print(f"🗑️ Backup eliminado: {file_path.name}")
                except Exception as e:
                    console.print(f"⚠️ Error eliminando {file_path.name}: {e}")
        
        console.print(f"✅ Limpieza completada. Manteniendo {min(len(backup_files), MAX_BACKUPS)} backups")
        
    except Exception as e:
        console.print(f"❌ Error en limpieza: {e}")


def verify_backup(backup_path: Path):
    """Verificar integridad del backup."""
    try:
        if backup_path.suffix == '.gz':
            # Verificar archivo comprimido
            with gzip.open(backup_path, 'rb') as f:
                content = f.read(1024)  # Leer primeros 1KB
                if b'-- PostgreSQL database dump' in content:
                    console.print("✅ Backup verificado correctamente")
                    return True
        else:
            # Verificar archivo SQL
            with open(backup_path, 'r') as f:
                content = f.read(1024)
                if '-- PostgreSQL database dump' in content:
                    console.print("✅ Backup verificado correctamente")
                    return True
        
        console.print("⚠️ Backup no verificado correctamente")
        return False
        
    except Exception as e:
        console.print(f"❌ Error verificando backup: {e}")
        return False


def get_backup_stats():
    """Obtener estadísticas de backups."""
    try:
        backup_files = []
        total_size = 0
        
        for ext in ['*.sql', '*.sql.gz']:
            for file_path in BACKUP_DIR.glob(ext):
                backup_files.append(file_path)
                total_size += file_path.stat().st_size
        
        if backup_files:
            oldest_backup = min(backup_files, key=lambda x: x.stat().st_mtime)
            newest_backup = max(backup_files, key=lambda x: x.stat().st_mtime)
            
            stats = {
                "total_backups": len(backup_files),
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "oldest_backup": datetime.fromtimestamp(oldest_backup.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "newest_backup": datetime.fromtimestamp(newest_backup.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "compression_enabled": COMPRESS_BACKUPS,
                "max_backups": MAX_BACKUPS
            }
            
            return stats
        else:
            return {"total_backups": 0, "message": "No hay backups disponibles"}
            
    except Exception as e:
        console.print(f"❌ Error obteniendo estadísticas: {e}")
        return {"error": str(e)}


def main():
    """Función principal."""
    console.print(Panel.fit("💾 BACKUP AUTOMÁTICO - SISTEMA PUERTA GRANDE", style="bold blue"))
    
    try:
        # Crear directorio de backup
        create_backup_directory()
        
        # Probar conexión
        if not test_database_connection():
            console.print("❌ No se puede conectar a la base de datos")
            return False
        
        # Crear backup
        backup_path = create_backup()
        if not backup_path:
            console.print("❌ Error creando backup")
            return False
        
        # Verificar backup
        if not verify_backup(backup_path):
            console.print("⚠️ Backup no verificado correctamente")
        
        # Limpiar backups antiguos
        cleanup_old_backups()
        
        # Mostrar estadísticas
        stats = get_backup_stats()
        console.print(Panel.fit(f"📊 ESTADÍSTICAS DE BACKUP\n{stats}", style="bold green"))
        
        console.print("✅ Backup completado exitosamente")
        return True
        
    except Exception as e:
        console.print(f"❌ Error en backup: {e}")
        logger.error(f"Error en backup: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 