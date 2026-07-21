"""
Configuración centralizada para el backend del proyecto Puerta Grande.
"""

import logging
from typing import Optional

from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

# Import absoluto a proposito: config se importa como modulo suelto (no como
# paquete), asi que `from .secrets_manager import ...` fallaba siempre y
# dejaba SECRETS_AVAILABLE en False de forma permanente y silenciosa.
try:
    from secrets_manager import get_secret, initialize_secrets

    SECRETS_AVAILABLE = True
except ImportError:
    SECRETS_AVAILABLE = False

# Settings que pueden sobrescribirse desde el gestor de secretos. Se listan
# explicitamente para que un secreto guardado con un nombre arbitrario no
# pueda pisar cualquier atributo de configuracion.
OVERRIDABLE_SECRETS = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
    "SECRET_KEY",
    "JWT_SECRET_KEY",
    "NEWS_API_KEY",
    "ALPHA_VANTAGE_API_KEY",
    "POLYGON_API_KEY",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SLACK_WEBHOOK_URL",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
)


class Settings(BaseSettings):
    """Configuración centralizada de la aplicación."""

    # =============================================================================
    # CONFIGURACIÓN DE ENTORNO
    # =============================================================================
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # =============================================================================
    # CONFIGURACIÓN DE BASE DE DATOS
    # =============================================================================
    DATABASE_URL: str = (
        "postgresql://postgres:password@localhost:5432/financial_sentiment"
    )
    DB_HOST: str = "localhost"
    DB_NAME: str = "financial_sentiment"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "password"
    DB_PORT: int = 5432
    DB_POOL_MAX_CONNECTIONS: int = 10
    DB_CONNECT_TIMEOUT: int = 5

    # Schemas donde dbt materializa los modelos. El backend solo lee de marts;
    # ver dbt/macros/generate_schema_name.sql.
    DBT_MARTS_SCHEMA: str = "marts"
    DBT_STAGING_SCHEMA: str = "staging"

    # Compatibility aliases
    @property
    def DATABASE_HOST(self):
        return self.DB_HOST

    @property
    def DATABASE_NAME(self):
        return self.DB_NAME

    @property
    def DATABASE_USER(self):
        return self.DB_USER

    @property
    def DATABASE_PASSWORD(self):
        return self.DB_PASSWORD

    @property
    def DATABASE_PORT(self):
        return self.DB_PORT

    # =============================================================================
    # CONFIGURACIÓN DE REDIS
    # =============================================================================
    REDIS_URL: str = "redis://localhost:6379"
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # =============================================================================
    # CONFIGURACIÓN DE AUTENTICACIÓN
    # =============================================================================
    SECRET_KEY: str = "your-secret-key-change-in-production"
    JWT_SECRET_KEY: str = "your-super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # =============================================================================
    # CONFIGURACIÓN DE CORS
    # =============================================================================
    CORS_ORIGINS: str = (
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173"
    )

    # CORS_ORIGINS se maneja como string simple, se convierte a lista en el código

    # =============================================================================
    # CONFIGURACIÓN DE WEBSOCKET
    # =============================================================================
    WEBSOCKET_ENABLED: bool = True
    WEBSOCKET_UPDATE_INTERVAL: int = 30
    WEBSOCKET_MAX_CONNECTIONS: int = 100

    # =============================================================================
    # CONFIGURACIÓN DE ALERTAS
    # =============================================================================
    ALERT_SENTIMENT_THRESHOLD: float = -0.5
    ALERT_VOLATILITY_THRESHOLD: float = 0.1
    ALERT_CORRELATION_THRESHOLD: float = 0.3
    ALERT_SENTIMENT_SPIKE_THRESHOLD: float = 0.8

    # Configuración de notificaciones
    ENABLE_EMAIL_ALERTS: bool = False
    ENABLE_WEBHOOK_ALERTS: bool = False
    ENABLE_SLACK_ALERTS: bool = False
    ENABLE_TELEGRAM_ALERTS: bool = False

    # Configuración de email
    SMTP_SERVER: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    FROM_EMAIL: str = "alerts@puertagrande.com"
    TO_EMAILS: str = ""

    # Configuración de webhooks
    WEBHOOK_URLS: str = ""
    SLACK_WEBHOOK_URL: str = ""
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # =============================================================================
    # CONFIGURACIÓN DE AWS
    # =============================================================================
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_DEFAULT_REGION: str = "us-east-1"

    # Configuración de S3
    S3_BUCKET_NAME: str = "tu-bucket-name"
    S3_RAW_PREFIX: str = "raw/"
    S3_PROCESSED_PREFIX: str = "processed/"

    # Configuración de Kinesis
    KINESIS_STREAM_NAME: str = "financial-data-stream"
    KINESIS_SHARD_COUNT: int = 1

    # Configuración de Lambda
    LAMBDA_FUNCTION_NAME: str = "financial-data-processor"
    LAMBDA_TIMEOUT: int = 300
    LAMBDA_MEMORY_SIZE: int = 512

    # Configuración de MWAA
    MWAA_ENVIRONMENT_NAME: str = "financial-sentiment-mwaa"
    MWAA_REGION: str = "us-east-1"

    # Configuración de Redshift
    REDSHIFT_HOST: Optional[str] = None
    REDSHIFT_PORT: int = 5439
    REDSHIFT_DATABASE: str = "tu_database"
    REDSHIFT_USERNAME: Optional[str] = None
    REDSHIFT_PASSWORD: Optional[str] = None
    REDSHIFT_MASTER_PASSWORD: Optional[str] = None
    REDSHIFT_REGION: str = "us-east-1"

    # =============================================================================
    # CONFIGURACIÓN DE LA API
    # =============================================================================
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000

    # =============================================================================
    # CONFIGURACIÓN DE CACHÉ
    # =============================================================================
    CACHE_ENABLED: bool = True
    CACHE_TTL: int = 3600
    CACHE_MAX_SIZE: int = 1000

    # =============================================================================
    # CONFIGURACIÓN DE RATE LIMITING
    # =============================================================================
    RATE_LIMITING_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW: int = 3600

    # =============================================================================
    # CONFIGURACIÓN DE MONITOREO
    # =============================================================================
    ENABLE_METRICS: bool = True
    METRICS_PORT: int = 9090
    CLOUDWATCH_LOG_GROUP: str = "/aws/lambda/financial-data-processor"
    SNS_TOPIC_ARN: str = "arn:aws:sns:us-east-1:123456789012:financial-alerts"

    # =============================================================================
    # CONFIGURACIÓN DE LOGGING
    # =============================================================================
    LOG_FILE_PATH: str = "./logs/app.log"
    LOG_MAX_SIZE: str = "10MB"
    LOG_BACKUP_COUNT: int = 5

    # =============================================================================
    # CONFIGURACIÓN DE API KEYS
    # =============================================================================
    NEWS_API_KEY: Optional[str] = None
    ALPHA_VANTAGE_API_KEY: Optional[str] = None
    POLYGON_API_KEY: Optional[str] = None

    # =============================================================================
    # CONFIGURACIÓN DE dbt
    # =============================================================================
    DBT_PROJECT_NAME: str = "financial_sentiment"
    DBT_PROFILE_NAME: str = "financial_sentiment"

    # =============================================================================
    # CONFIGURACIÓN DE AIRFLOW
    # =============================================================================
    AIRFLOW_HOME: str = "/opt/airflow"
    AIRFLOW__CORE__EXECUTOR: str = "LocalExecutor"
    AIRFLOW__CORE__SQL_ALCHEMY_CONN: str = "sqlite:////opt/airflow/airflow.db"
    AIRFLOW_UID: int = 50000
    AIRFLOW_PROJ_DIR: str = "."
    AIRFLOW_IMAGE_NAME: str = "apache/airflow:2.8.3"

    # =============================================================================
    # CONFIGURACIÓN DEL PIPELINE DE DATOS
    # =============================================================================
    DATA_DIR: str = "./data"
    LOGS_DIR: str = "./logs"

    # =============================================================================
    # CONFIGURACIÓN DE GESTIÓN DE SECRETOS
    # =============================================================================
    USE_SECRETS_MANAGER: bool = True
    SECRETS_MANAGER_REGION: str = "us-east-1"

    class Config:
        env_file = ".env"
        case_sensitive = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._load_secrets_from_manager()

    def _load_secrets_from_manager(self):
        """
        Sobrescribe settings con valores del gestor de secretos, si hay.

        La version anterior llamaba a secrets_manager.get_database_credentials(),
        get_api_keys(), get_jwt_secrets() y tres metodos mas que no existen en
        SecretsManager, ademas de tres funciones nunca importadas. Nunca se
        ejecuto: el import relativo `from .secrets_manager` siempre falla al
        importarse config como modulo suelto, con lo cual SECRETS_AVAILABLE
        quedaba en False y el bloque entero se salteaba. Esta version usa
        get_secret(), que es la API que el modulo realmente expone.
        """
        if not SECRETS_AVAILABLE or not self.USE_SECRETS_MANAGER:
            return

        for name in OVERRIDABLE_SECRETS:
            try:
                value = get_secret(name)
            except Exception as exc:  # noqa: BLE001
                logger.warning("No se pudo leer el secreto %s: %s", name, exc)
                continue

            if value in (None, ""):
                continue

            # El tipo declarado en el modelo manda: los secretos se guardan
            # como texto y DB_PORT tiene que seguir siendo int.
            current = getattr(self, name, None)
            try:
                setattr(
                    self, name, type(current)(value) if current is not None else value
                )
            except (TypeError, ValueError) as exc:
                logger.warning("Secreto %s con formato invalido: %s", name, exc)

        # DATABASE_URL se deriva de las partes ya resueltas, para que no quede
        # apuntando a la base vieja si las credenciales vinieron del gestor.
        self.DATABASE_URL = (
            f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )


# Instancia global de configuración
settings = Settings()

# Inicializar secretos si están disponibles
if SECRETS_AVAILABLE:
    try:
        initialize_secrets()
    except Exception as e:
        print(f"⚠️ Error inicializando secretos: {e}")


def get_settings() -> Settings:
    """Obtener la configuración de la aplicación."""
    return settings


def is_production() -> bool:
    """Verificar si estamos en producción."""
    return settings.ENVIRONMENT == "production"


def is_development() -> bool:
    """Verificar si estamos en desarrollo."""
    return settings.ENVIRONMENT == "development"


def is_testing() -> bool:
    """Verificar si estamos en testing."""
    return settings.ENVIRONMENT == "testing"
