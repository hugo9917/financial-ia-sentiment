#!/usr/bin/env python3
"""
Script para obtener datos reales de precios de acciones usando Alpha Vantage.
"""

import requests
import psycopg2
import os
import time
from datetime import datetime, date
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()

# Configuración
# La clave se lee del entorno. Estuvo hardcodeada en este archivo, que vive en
# un repositorio publico: esa clave debe considerarse comprometida y rotarse.
ALPHA_VANTAGE_API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY")
PG_HOST = os.getenv("PG_HOST", "db")
PG_DB = os.getenv("PG_DB", "financial_sentiment")
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "password")
PG_PORT = int(os.getenv("PG_PORT", "5432"))

# Símbolos de acciones para obtener datos
STOCK_SYMBOLS = [
    "AAPL", "GOOGL", "MSFT", "TSLA", "META"
]

def get_stock_data_alpha_vantage(symbol):
    """Obtener datos de acciones de Alpha Vantage."""
    try:
        # Obtener datos de precios diarios
        url = "https://www.alphavantage.co/query"
        params = {
            "function": "TIME_SERIES_DAILY",
            "symbol": symbol,
            "apikey": ALPHA_VANTAGE_API_KEY,
            "outputsize": "compact"  # Últimos 100 días
        }
        
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        
        data = response.json()
        
        # Verificar si hay error en la respuesta
        if "Error Message" in data:
            console.print(f"❌ Error en API para {symbol}: {data['Error Message']}")
            return None
        
        if "Note" in data:
            console.print(f"⚠️  Rate limit alcanzado para {symbol}: {data['Note']}")
            return None
        
        time_series = data.get("Time Series (Daily)", {})
        if not time_series:
            console.print(f"⚠️  No hay datos disponibles para {symbol}")
            return None
        
        # Obtener el último día disponible
        latest_date = max(time_series.keys())
        latest_data = time_series[latest_date]
        
        # Obtener datos del día anterior para calcular cambios
        dates = sorted(time_series.keys())
        if len(dates) >= 2:
            previous_date = dates[-2]
            previous_data = time_series[previous_date]
            previous_close = float(previous_data.get("4. close", 0))
        else:
            previous_close = float(latest_data.get("4. close", 0))
        
        current_close = float(latest_data.get("4. close", 0))
        change = current_close - previous_close
        change_percent = (change / previous_close * 100) if previous_close > 0 else 0
        
        stock_data = {
            "symbol": symbol,
            "timestamp": datetime.strptime(latest_date, "%Y-%m-%d").date(),
            "open": float(latest_data.get("1. open", 0)),
            "high": float(latest_data.get("2. high", 0)),
            "low": float(latest_data.get("3. low", 0)),
            "close": current_close,
            "volume": int(latest_data.get("5. volume", 0)),
            "change": round(change, 2),
            "change_percent": round(change_percent, 2)
        }
        
        console.print(f"✅ Datos obtenidos para {symbol}: ${stock_data['close']} ({stock_data['change_percent']:+.2f}%)")
        return stock_data
        
    except requests.RequestException as e:
        console.print(f"❌ Error de conexión para {symbol}: {e}")
        return None
    except Exception as e:
        console.print(f"❌ Error inesperado para {symbol}: {e}")
        return None

def insert_stock_data_to_db(stock_data_list):
    """Insertar datos de acciones en la base de datos."""
    try:
        conn = psycopg2.connect(
            host=PG_HOST,
            database=PG_DB,
            user=PG_USER,
            password=PG_PASSWORD,
            port=PG_PORT,
        )
        cur = conn.cursor()
        
        inserted_count = 0
        for stock_data in stock_data_list:
            try:
                cur.execute("""
                    INSERT INTO stock_prices (symbol, timestamp, open, high, low, close, volume)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, timestamp) DO UPDATE SET
                        open = EXCLUDED.open,
                        high = EXCLUDED.high,
                        low = EXCLUDED.low,
                        close = EXCLUDED.close,
                        volume = EXCLUDED.volume
                """, (
                    stock_data["symbol"],
                    stock_data["timestamp"],
                    stock_data["open"],
                    stock_data["high"],
                    stock_data["low"],
                    stock_data["close"],
                    stock_data["volume"]
                ))
                inserted_count += 1
            except Exception as e:
                console.print(f"⚠️  Error insertando datos de {stock_data['symbol']}: {e}")
                continue
        
        conn.commit()
        cur.close()
        conn.close()
        
        console.print(f"✅ {inserted_count} registros de acciones insertados en la base de datos")
        return inserted_count
        
    except Exception as e:
        console.print(f"❌ Error conectando a la base de datos: {e}")
        return 0

def main():
    """Función principal."""
    console.print("🚀 [bold green]Obteniendo Datos Reales de Acciones con Alpha Vantage[/bold green]")
    console.print("=" * 70)
    console.print("⚠️  Nota: Alpha Vantage tiene un límite de 25 requests/día en el plan gratuito")
    console.print("   Procesando solo los primeros símbolos para respetar el límite...")
    console.print()
    
    # Limitar a los primeros 5 símbolos para no exceder el límite gratuito
    symbols_to_process = STOCK_SYMBOLS[:5]
    console.print(f"📊 Procesando {len(symbols_to_process)} símbolos: {', '.join(symbols_to_process)}")
    console.print()
    
    stock_data_list = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Procesando acciones...", total=len(symbols_to_process))
        
        for symbol in symbols_to_process:
            progress.update(task, description=f"Procesando {symbol}...")
            
            # Obtener datos de la acción
            stock_data = get_stock_data_alpha_vantage(symbol)
            if stock_data:
                stock_data_list.append(stock_data)
            
            # Pausa entre requests para respetar rate limits
            time.sleep(1)
            progress.advance(task)
    
    # Insertar datos en la base de datos
    if stock_data_list:
        console.print(f"\n💾 [bold blue]Insertando {len(stock_data_list)} registros en la base de datos...[/bold blue]")
        inserted_count = insert_stock_data_to_db(stock_data_list)
    else:
        console.print("\n⚠️  No se obtuvieron datos de acciones")
        inserted_count = 0
    
    # Resumen
    console.print("\n" + "=" * 70)
    console.print(f"✅ [bold green]Proceso completado exitosamente![/bold green]")
    console.print(f"📊 Símbolos procesados: {len(symbols_to_process)}")
    console.print(f"📈 Datos obtenidos: {len(stock_data_list)}")
    console.print(f"💾 Registros insertados: {inserted_count}")
    
    if stock_data_list:
        console.print("\n📊 Resumen de precios:")
        for stock in stock_data_list:
            console.print(f"   • {stock['symbol']}: ${stock['close']:.2f} ({stock['change_percent']:+.2f}%)")
    
    console.print("\n🌐 Puedes ver los datos en:")
    console.print("   • Frontend: http://localhost:3000")
    console.print("   • Backend API: http://localhost:8000/api/stocks/prices")
    console.print("\n💡 Para obtener más datos, considera:")
    console.print("   • Actualizar a un plan pago de Alpha Vantage")
    console.print("   • Usar múltiples API keys")
    console.print("   • Implementar un sistema de rotación de APIs")

if __name__ == "__main__":
    main()
