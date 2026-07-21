"""
Acceso a PostgreSQL para el backend.

El backend es solo-lectura sobre los modelos que construye dbt: no calcula
agregaciones ni escribe en la base. Toda la logica de transformacion vive en
dbt/models, y aca solo se sirve lo ya materializado.
"""

import logging
from contextlib import contextmanager

import psycopg2
from config import settings
from psycopg2 import OperationalError
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

logger = logging.getLogger(__name__)

_pool: ThreadedConnectionPool | None = None


class DatabaseUnavailable(RuntimeError):
    """La base no esta accesible o el pool no fue inicializado."""


def init_pool() -> None:
    """Crea el pool de conexiones. Se llama una vez en el startup de la app."""
    global _pool

    if _pool is not None:
        return

    try:
        _pool = ThreadedConnectionPool(
            minconn=1,
            maxconn=settings.DB_POOL_MAX_CONNECTIONS,
            host=settings.DB_HOST,
            dbname=settings.DB_NAME,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
            port=settings.DB_PORT,
            connect_timeout=settings.DB_CONNECT_TIMEOUT,
        )
        logger.info(
            "Pool de conexiones inicializado (max=%s) contra %s:%s/%s",
            settings.DB_POOL_MAX_CONNECTIONS,
            settings.DB_HOST,
            settings.DB_PORT,
            settings.DB_NAME,
        )
    except OperationalError as exc:
        # No se aborta el arranque: la app debe poder levantar y responder
        # /health en rojo aunque la base todavia no este lista. En docker-compose
        # el backend puede ganarle la carrera al contenedor de postgres.
        logger.error("No se pudo inicializar el pool de conexiones: %s", exc)
        _pool = None


def close_pool() -> None:
    """Cierra el pool en el shutdown de la app."""
    global _pool

    if _pool is not None:
        _pool.closeall()
        _pool = None
        logger.info("Pool de conexiones cerrado")


@contextmanager
def get_cursor():
    """
    Entrega un cursor que devuelve dicts, y garantiza que la conexion vuelva
    al pool incluso si la query falla.
    """
    if _pool is None:
        # Reintento perezoso: cubre el caso de que la base no estuviera lista
        # durante el startup pero si lo este ahora.
        init_pool()

    if _pool is None:
        raise DatabaseUnavailable("El pool de conexiones no esta disponible")

    conn = _pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def fetch_all(query: str, params: tuple | None = None) -> list[dict]:
    """Ejecuta una query y devuelve todas las filas como lista de dicts."""
    with get_cursor() as cur:
        cur.execute(query, params)
        return [dict(row) for row in cur.fetchall()]


def fetch_one(query: str, params: tuple | None = None) -> dict | None:
    """Ejecuta una query y devuelve la primera fila, o None."""
    with get_cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return dict(row) if row else None


def check_connection() -> bool:
    """Ping para el health check."""
    try:
        with get_cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return True
    except (DatabaseUnavailable, psycopg2.Error) as exc:
        logger.warning("Health check de base fallido: %s", exc)
        return False


def table_exists(table_name: str, schema: str = "public") -> bool:
    """
    Indica si una tabla/vista existe. Se usa para diferenciar 'todavia no
    corrio dbt' de 'no hay datos', que son dos problemas distintos.
    """
    row = fetch_one(
        """
        SELECT 1 AS present
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name = %s
        """,
        (schema, table_name),
    )
    return row is not None
