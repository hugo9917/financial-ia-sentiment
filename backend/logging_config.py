#!/usr/bin/env python3
"""
Configuración de logging estructurado para el sistema Puerta Grande.
"""

import json
import logging
import logging.handlers
from datetime import datetime
from pathlib import Path
from typing import Any, Dict


class StructuredFormatter(logging.Formatter):
    """Formateador de logs estructurado en JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Formatear registro de log como JSON."""
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Agregar campos adicionales si existen
        if hasattr(record, "request_id"):
            log_entry["request_id"] = record.request_id

        if hasattr(record, "user_id"):
            log_entry["user_id"] = record.user_id

        if hasattr(record, "endpoint"):
            log_entry["endpoint"] = record.endpoint

        if hasattr(record, "method"):
            log_entry["method"] = record.method

        if hasattr(record, "status_code"):
            log_entry["status_code"] = record.status_code

        if hasattr(record, "response_time"):
            log_entry["response_time"] = record.response_time

        # Agregar excepción si existe
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


class ColoredFormatter(logging.Formatter):
    """Formateador de logs con colores para consola."""

    COLORS = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[35m",  # Magenta
        "RESET": "\033[0m",  # Reset
    }

    def format(self, record: logging.LogRecord) -> str:
        """Formatear registro con colores."""
        color = self.COLORS.get(record.levelname, self.COLORS["RESET"])
        reset = self.COLORS["RESET"]

        # Formato básico con colores
        formatted = f"{color}[{record.levelname}]{reset} {record.getMessage()}"

        # Agregar información adicional
        if hasattr(record, "request_id"):
            formatted += f" | Request: {record.request_id}"

        if hasattr(record, "endpoint"):
            formatted += f" | {record.method} {record.endpoint}"

        if hasattr(record, "response_time"):
            formatted += f" | {record.response_time}ms"

        return formatted


def setup_logging(
    log_level: str = "INFO",
    log_dir: str = "logs",
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    enable_console: bool = True,
    enable_file: bool = True,
    enable_json: bool = False,
) -> None:
    """Configurar sistema de logging."""

    # Crear directorio de logs
    log_path = Path(log_dir)
    log_path.mkdir(exist_ok=True)

    # Configurar nivel de logging
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Configurar logger raíz
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Limpiar handlers existentes
    root_logger.handlers.clear()

    # Handler para consola
    if enable_console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_formatter = ColoredFormatter()
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    # Handler para archivo de texto
    if enable_file:
        file_handler = logging.handlers.RotatingFileHandler(
            log_path / "app.log",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)

    # Handler para logs JSON (para análisis)
    if enable_json:
        json_handler = logging.handlers.RotatingFileHandler(
            log_path / "app.json",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        json_handler.setLevel(level)
        json_formatter = StructuredFormatter()
        json_handler.setFormatter(json_formatter)
        root_logger.addHandler(json_handler)

    # Handler para errores críticos
    error_handler = logging.handlers.RotatingFileHandler(
        log_path / "errors.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    error_handler.setLevel(logging.ERROR)
    error_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s\n"
        "Exception: %(exc_info)s\n"
        "---\n"
    )
    error_handler.setFormatter(error_formatter)
    root_logger.addHandler(error_handler)

    # Configurar loggers específicos
    setup_specific_loggers()


def setup_specific_loggers():
    """Configurar loggers específicos para diferentes módulos."""

    # Logger para base de datos
    db_logger = logging.getLogger("database")
    db_logger.setLevel(logging.INFO)

    # Logger para API
    api_logger = logging.getLogger("api")
    api_logger.setLevel(logging.INFO)

    # Logger para WebSocket
    ws_logger = logging.getLogger("websocket")
    ws_logger.setLevel(logging.INFO)

    # Logger para autenticación
    auth_logger = logging.getLogger("auth")
    auth_logger.setLevel(logging.INFO)

    # Logger para ingesta de datos
    ingestion_logger = logging.getLogger("ingestion")
    ingestion_logger.setLevel(logging.INFO)

    # Logger para análisis de sentimiento
    sentiment_logger = logging.getLogger("sentiment")
    sentiment_logger.setLevel(logging.INFO)


def log_request(
    logger: logging.Logger,
    request_id: str,
    method: str,
    endpoint: str,
    status_code: int,
    response_time: float,
    user_id: str = None,
    extra_data: Dict[str, Any] = None,
):
    """Log de request HTTP estructurado."""
    log_data = {
        "request_id": request_id,
        "method": method,
        "endpoint": endpoint,
        "status_code": status_code,
        "response_time": response_time,
    }

    if user_id:
        log_data["user_id"] = user_id

    if extra_data:
        log_data.update(extra_data)

    # Crear registro con datos adicionales
    record = logging.LogRecord(
        name=logger.name,
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg=f"{method} {endpoint} - {status_code} ({response_time}ms)",
        args=(),
        exc_info=None,
    )

    # Agregar atributos personalizados
    for key, value in log_data.items():
        setattr(record, key, value)

    logger.handle(record)


def log_error(
    logger: logging.Logger,
    error: Exception,
    context: Dict[str, Any] = None,
    request_id: str = None,
):
    """Log de error estructurado."""
    error_data = {
        "error_type": type(error).__name__,
        "error_message": str(error),
        "error_module": error.__class__.__module__,
    }

    if request_id:
        error_data["request_id"] = request_id

    if context:
        error_data.update(context)

    logger.error(
        f"Error: {error_data['error_type']} - {error_data['error_message']}",
        extra=error_data,
        exc_info=True,
    )


def log_performance(
    logger: logging.Logger,
    operation: str,
    duration: float,
    success: bool,
    details: Dict[str, Any] = None,
):
    """Log de métricas de performance."""
    perf_data = {"operation": operation, "duration": duration, "success": success}

    if details:
        perf_data.update(details)

    level = logging.INFO if success else logging.WARNING
    outcome = "SUCCESS" if success else "FAILED"
    message = f"Performance: {operation} - {duration:.2f}ms - {outcome}"

    logger.log(level, message, extra=perf_data)


def log_security_event(
    logger: logging.Logger,
    event_type: str,
    user_id: str = None,
    ip_address: str = None,
    details: Dict[str, Any] = None,
):
    """Log de eventos de seguridad."""
    security_data = {"event_type": event_type, "timestamp": datetime.now().isoformat()}

    if user_id:
        security_data["user_id"] = user_id

    if ip_address:
        security_data["ip_address"] = ip_address

    if details:
        security_data.update(details)

    logger.warning(f"Security Event: {event_type}", extra=security_data)


def get_logger(name: str) -> logging.Logger:
    """Obtener logger configurado."""
    return logging.getLogger(name)


def cleanup_old_logs(log_dir: str = "logs", days: int = 30):
    """Limpiar logs antiguos."""
    try:
        log_path = Path(log_dir)
        if not log_path.exists():
            return

        cutoff_date = datetime.now().timestamp() - (days * 24 * 60 * 60)

        for log_file in log_path.glob("*.log*"):
            if log_file.stat().st_mtime < cutoff_date:
                log_file.unlink()
                print(f"🗑️ Log eliminado: {log_file}")

    except Exception as e:
        print(f"❌ Error limpiando logs: {e}")


# Configuración por defecto
if __name__ == "__main__":
    setup_logging(
        log_level="INFO", enable_console=True, enable_file=True, enable_json=True
    )

    logger = get_logger(__name__)
    logger.info("Sistema de logging configurado correctamente")
