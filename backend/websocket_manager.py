#!/usr/bin/env python3
"""
Manager de WebSocket para el sistema Puerta Grande.
Maneja conexiones en tiempo real para actualizaciones de datos.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Set

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manager para manejar conexiones WebSocket."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.connection_data: Dict[WebSocket, Dict] = {}

    async def connect(self, websocket: WebSocket):
        """Conectar un nuevo cliente WebSocket."""
        try:
            await websocket.accept()
            self.active_connections.add(websocket)
            self.connection_data[websocket] = {
                "connected_at": datetime.now(),
                "last_activity": datetime.now(),
                "subscriptions": [],
            }
            logger.info(
                f"🔗 Cliente WebSocket conectado. Total: {len(self.active_connections)}"
            )

            # Enviar mensaje de bienvenida
            await self.send_personal_message(
                {
                    "type": "connection",
                    "status": "connected",
                    "message": "Conectado al sistema Puerta Grande",
                    "timestamp": datetime.now().isoformat(),
                },
                websocket,
            )

        except Exception as e:
            logger.error(f"❌ Error conectando WebSocket: {e}")

    def disconnect(self, websocket: WebSocket):
        """Desconectar un cliente WebSocket."""
        try:
            self.active_connections.remove(websocket)
            if websocket in self.connection_data:
                del self.connection_data[websocket]
            logger.info(
                "🔌 Cliente WebSocket desconectado. Total: "
                f"{len(self.active_connections)}"
            )
        except Exception as e:
            logger.error(f"❌ Error desconectando WebSocket: {e}")

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Enviar mensaje personalizado a un cliente específico."""
        try:
            await websocket.send_text(json.dumps(message))
            if websocket in self.connection_data:
                self.connection_data[websocket]["last_activity"] = datetime.now()
        except Exception as e:
            logger.error(f"❌ Error enviando mensaje personalizado: {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: dict):
        """Enviar mensaje a todos los clientes conectados."""
        if not self.active_connections:
            return

        disconnected = set()
        for connection in self.active_connections:
            try:
                await connection.send_text(json.dumps(message))
                if connection in self.connection_data:
                    self.connection_data[connection]["last_activity"] = datetime.now()
            except Exception as e:
                logger.error(f"❌ Error enviando broadcast: {e}")
                disconnected.add(connection)

        # Limpiar conexiones desconectadas
        for connection in disconnected:
            self.disconnect(connection)

    async def broadcast_stock_update(self, symbol: str, data: dict):
        """Enviar actualización de stock a todos los clientes."""
        message = {
            "type": "stock_update",
            "symbol": symbol,
            "data": data,
            "timestamp": datetime.now().isoformat(),
        }
        await self.broadcast(message)

    async def broadcast_news_update(self, news: dict):
        """Enviar actualización de noticias a todos los clientes."""
        message = {
            "type": "news_update",
            "news": news,
            "timestamp": datetime.now().isoformat(),
        }
        await self.broadcast(message)

    async def broadcast_sentiment_update(self, sentiment: dict):
        """Enviar actualización de sentimiento a todos los clientes."""
        message = {
            "type": "sentiment_update",
            "sentiment": sentiment,
            "timestamp": datetime.now().isoformat(),
        }
        await self.broadcast(message)

    def get_connection_stats(self) -> dict:
        """Obtener estadísticas de conexiones."""
        return {
            "total_connections": len(self.active_connections),
            "connections": [
                {
                    "connected_at": data["connected_at"].isoformat(),
                    "last_activity": data["last_activity"].isoformat(),
                    "subscriptions": data["subscriptions"],
                }
                for data in self.connection_data.values()
            ],
        }


# Instancia global del manager
manager = ConnectionManager()


async def websocket_endpoint(websocket: WebSocket):
    """Endpoint principal de WebSocket."""
    await manager.connect(websocket)
    try:
        while True:
            # Esperar mensajes del cliente
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                await handle_websocket_message(websocket, message)
            except json.JSONDecodeError:
                await manager.send_personal_message(
                    {"type": "error", "message": "Mensaje JSON inválido"}, websocket
                )

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"❌ Error en WebSocket endpoint: {e}")
        manager.disconnect(websocket)


async def handle_websocket_message(websocket: WebSocket, message: dict):
    """Manejar mensajes recibidos del cliente WebSocket."""
    try:
        message_type = message.get("type")

        if message_type == "ping":
            await manager.send_personal_message(
                {"type": "pong", "timestamp": datetime.now().isoformat()}, websocket
            )

        elif message_type == "subscribe":
            symbol = message.get("symbol")
            if symbol:
                if websocket in manager.connection_data:
                    if (
                        symbol
                        not in manager.connection_data[websocket]["subscriptions"]
                    ):
                        manager.connection_data[websocket]["subscriptions"].append(
                            symbol
                        )
                await manager.send_personal_message(
                    {
                        "type": "subscription",
                        "status": "subscribed",
                        "symbol": symbol,
                        "message": f"Suscrito a actualizaciones de {symbol}",
                    },
                    websocket,
                )

        elif message_type == "unsubscribe":
            symbol = message.get("symbol")
            if symbol and websocket in manager.connection_data:
                if symbol in manager.connection_data[websocket]["subscriptions"]:
                    manager.connection_data[websocket]["subscriptions"].remove(symbol)
                await manager.send_personal_message(
                    {
                        "type": "subscription",
                        "status": "unsubscribed",
                        "symbol": symbol,
                        "message": f"Desuscrito de {symbol}",
                    },
                    websocket,
                )

        elif message_type == "get_stats":
            stats = manager.get_connection_stats()
            await manager.send_personal_message(
                {"type": "stats", "data": stats}, websocket
            )

        else:
            await manager.send_personal_message(
                {
                    "type": "error",
                    "message": f"Tipo de mensaje no reconocido: {message_type}",
                },
                websocket,
            )

    except Exception as e:
        logger.error(f"❌ Error manejando mensaje WebSocket: {e}")
        await manager.send_personal_message(
            {"type": "error", "message": "Error interno del servidor"}, websocket
        )


def _latest_prices_by_symbol() -> list[dict]:
    """
    Ultima observacion de precio de cada simbolo, desde el modelo de staging.

    DISTINCT ON es la forma idiomatica en PostgreSQL de resolver un "ultimo
    por grupo" en una sola pasada, sin subconsulta de maximos.
    """
    import db
    from config import settings

    return db.fetch_all(f"""
        SELECT DISTINCT ON (symbol)
            symbol, price_at, close_price, price_change, price_change_percent
        FROM {settings.DBT_STAGING_SCHEMA}.stg_stock_prices
        ORDER BY symbol, price_at DESC
        """)


async def background_task():
    """
    Emite por WebSocket los ultimos precios reales que hay en la base.

    La version anterior transmitia precios generados con random.uniform(): el
    dashboard se veia vivo aunque la ingesta estuviera caida, que es el peor
    modo de falla posible en un panel financiero. Ahora, si no hay datos, no
    se emite nada y el heartbeat lo refleja.
    """
    while True:
        try:
            if manager.active_connections:
                prices = []
                data_available = False

                try:
                    prices = await asyncio.to_thread(_latest_prices_by_symbol)
                    data_available = True
                except Exception as exc:  # noqa: BLE001
                    # Base caida o modelos sin materializar: se informa en el
                    # heartbeat en vez de rellenar con valores inventados.
                    logger.warning("Sin datos para difundir: %s", exc)

                await manager.broadcast(
                    {
                        "type": "heartbeat",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "active_connections": len(manager.active_connections),
                        "data_available": data_available,
                    }
                )

                for row in prices:
                    await manager.broadcast_stock_update(
                        row["symbol"],
                        {
                            "price": float(row["close_price"]),
                            "change": (
                                float(row["price_change"])
                                if row["price_change"] is not None
                                else None
                            ),
                            "change_percent": (
                                float(row["price_change_percent"])
                                if row["price_change_percent"] is not None
                                else None
                            ),
                            "observed_at": row["price_at"].isoformat(),
                        },
                    )

            await asyncio.sleep(30)

        except Exception as e:
            logger.error(f"❌ Error en tarea de fondo: {e}")
            await asyncio.sleep(5)
