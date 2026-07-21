"""
Configuracion compartida de pytest para el backend.

Su ubicacion (backend/, no backend/tests/) es intencional: pytest inserta el
directorio del conftest en sys.path, y eso es lo que permite que los tests
hagan `import main` sin instalar el backend como paquete.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Debe quedar fijado antes de importar config, que lee el entorno al importarse.
os.environ.setdefault("ENVIRONMENT", "testing")


@pytest.fixture
def client(monkeypatch):
    """
    TestClient con el pool de conexiones desactivado.

    Ningun test toca PostgreSQL: cada uno declara explicitamente que devuelve
    la capa de datos. Un test que dependa de una base real no puede correr en
    CI y termina desactivado, que es como este proyecto llego a tener cero
    tests con un pipeline que decia ejecutarlos.
    """
    import db
    import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(db, "init_pool", lambda: None)
    monkeypatch.setattr(db, "close_pool", lambda: None)

    with TestClient(main.app) as test_client:
        yield test_client
