#!/usr/bin/env python3
"""
Gestor de secretos para el sistema Puerta Grande.
Maneja variables de entorno y secretos de forma segura.
"""

import base64
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


class SecretsManager:
    """Gestor de secretos para la aplicación."""

    def __init__(self, secret_key: Optional[str] = None):
        self.secret_key = secret_key or self._generate_secret_key()
        self.cipher_suite = Fernet(self.secret_key)
        self.secrets_file = Path(".secrets")
        self._load_secrets()

    def _generate_secret_key(self) -> bytes:
        """Generar una clave secreta para encriptación."""
        try:
            # Intentar cargar desde variable de entorno
            if os.getenv("SECRET_KEY"):
                return base64.urlsafe_b64encode(
                    os.getenv("SECRET_KEY").encode()[:32].ljust(32, b"0")
                )

            # Generar nueva clave
            key = Fernet.generate_key()
            logger.info("🔑 Nueva clave secreta generada")
            return key

        except Exception as e:
            logger.error(f"❌ Error generando clave secreta: {e}")
            # Clave por defecto (solo para desarrollo)
            return base64.urlsafe_b64encode(b"default_secret_key_32_bytes_long!")

    def _load_secrets(self):
        """Cargar secretos desde archivo."""
        try:
            if self.secrets_file.exists():
                with open(self.secrets_file, "rb") as f:
                    encrypted_data = f.read()
                    decrypted_data = self.cipher_suite.decrypt(encrypted_data)
                    self.secrets = json.loads(decrypted_data.decode())
                logger.info("🔐 Secretos cargados desde archivo")
            else:
                self.secrets = {}
                logger.info("📝 Archivo de secretos no encontrado, creando nuevo")
        except Exception as e:
            logger.error(f"❌ Error cargando secretos: {e}")
            self.secrets = {}

    def _save_secrets(self):
        """Guardar secretos en archivo encriptado."""
        try:
            encrypted_data = self.cipher_suite.encrypt(
                json.dumps(self.secrets).encode()
            )
            with open(self.secrets_file, "wb") as f:
                f.write(encrypted_data)
            logger.info("💾 Secretos guardados en archivo encriptado")
        except Exception as e:
            logger.error(f"❌ Error guardando secretos: {e}")

    def set_secret(self, key: str, value: str):
        """Establecer un secreto."""
        try:
            self.secrets[key] = value
            self._save_secrets()
            logger.info(f"🔐 Secreto '{key}' establecido")
        except Exception as e:
            logger.error(f"❌ Error estableciendo secreto '{key}': {e}")

    def get_secret(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Obtener un secreto."""
        try:
            # Prioridad: Variable de entorno > Secreto encriptado > Valor por defecto
            env_value = os.getenv(key)
            if env_value:
                return env_value

            secret_value = self.secrets.get(key)
            if secret_value:
                return secret_value

            return default
        except Exception as e:
            logger.error(f"❌ Error obteniendo secreto '{key}': {e}")
            return default

    def delete_secret(self, key: str):
        """Eliminar un secreto."""
        try:
            if key in self.secrets:
                del self.secrets[key]
                self._save_secrets()
                logger.info(f"🗑️ Secreto '{key}' eliminado")
        except Exception as e:
            logger.error(f"❌ Error eliminando secreto '{key}': {e}")

    def list_secrets(self) -> Dict[str, Any]:
        """Listar todos los secretos (sin mostrar valores)."""
        try:
            return {
                key: "***" if value else None for key, value in self.secrets.items()
            }
        except Exception as e:
            logger.error(f"❌ Error listando secretos: {e}")
            return {}

    def export_secrets(self) -> Dict[str, str]:
        """Exportar secretos para uso en variables de entorno."""
        try:
            return {key: value for key, value in self.secrets.items() if value}
        except Exception as e:
            logger.error(f"❌ Error exportando secretos: {e}")
            return {}


# Instancia global del gestor de secretos
secrets_manager = SecretsManager()


def get_secret(key: str, default: Optional[str] = None) -> Optional[str]:
    """Función helper para obtener secretos."""
    return secrets_manager.get_secret(key, default)


def set_secret(key: str, value: str):
    """Función helper para establecer secretos."""
    secrets_manager.set_secret(key, value)


# Claves que se siembran desde el entorno si todavia no estan en el store.
# NUNCA hardcodear valores aca: este archivo vive en un repo publico. Antes
# tenia las claves reales de NewsAPI y Alpha Vantage en texto plano (por eso
# hay que rotarlas). Ahora solo declara que nombres cargar desde os.environ.
SEEDED_SECRET_KEYS = (
    "NEWS_API_KEY",
    "ALPHA_VANTAGE_API_KEY",
    "POLYGON_API_KEY",
    "DATABASE_PASSWORD",
    "REDIS_PASSWORD",
    "JWT_SECRET_KEY",
    "ENCRYPTION_KEY",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "SENTRY_DSN",
)


def initialize_secrets():
    """
    Siembra el store de secretos desde variables de entorno.

    Solo copia claves que existan en os.environ y que no esten ya en el store.
    No inventa valores por defecto: un secreto ausente debe fallar de forma
    visible, no resolverse a una credencial de ejemplo.
    """
    import os

    try:
        for key in SEEDED_SECRET_KEYS:
            value = os.getenv(key)
            if value and not secrets_manager.get_secret(key):
                secrets_manager.set_secret(key, value)
                logger.info("🔐 Secreto sembrado desde el entorno: %s", key)

        logger.info("✅ Secretos inicializados correctamente")
    except Exception as e:
        logger.error(f"❌ Error inicializando secretos: {e}")


def create_env_file():
    """Crear archivo .env con los secretos actuales."""
    try:
        env_content = []
        secrets = secrets_manager.export_secrets()

        for key, value in secrets.items():
            env_content.append(f"{key}={value}")

        with open(".env", "w") as f:
            f.write("\n".join(env_content))

        logger.info("📝 Archivo .env creado con secretos actuales")
    except Exception as e:
        logger.error(f"❌ Error creando archivo .env: {e}")


if __name__ == "__main__":
    # Inicializar secretos si se ejecuta directamente
    initialize_secrets()
    create_env_file()

    print("🔐 Gestor de Secretos - Puerta Grande")
    print("=" * 50)
    print("Secretos disponibles:")
    for key, value in secrets_manager.list_secrets().items():
        print(f"  {key}: {value}")
