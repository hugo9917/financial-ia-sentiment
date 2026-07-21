#!/usr/bin/env python3
"""
Script para obtener datos reales de precios de acciones usando Yahoo Finance.
"""

import yfinance as yf
import psycopg2
import os
import time
from datetime import datetime, date, timedelta
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()

# Configuración
PG_HOST = os.getenv("PG_HOST", "db")
PG_DB = os.getenv("PG_DB", "financial_sentiment")
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "password")
PG_PORT = int(os.getenv("PG_PORT", "5432"))

# Símbolos de acciones para obtener datos
STOCK_SYMBOLS = [
    "AAPL", "GOOGL", "MSFT", "TSLA", "META"
]

def get_stock_data_yahoo_finance(symbol):
    """Obtener datos de acciones de Yahoo Finance."""
    try:
        # Crear objeto Ticker
        ticker = yf.Ticker(symbol)
        
        # Obtener datos históricos de los últimos 30 días
        hist = ticker.history(period="30d")
        
        if hist.empty:
            console.print(f"⚠️  No hay datos disponibles para {symbol}")
            return None
        
        # Obtener el último día disponible
        latest_data = hist.iloc[-1]
        
        # Obtener datos del día anterior para calcular cambios
        if len(hist) >= 2:
            previous_data = hist.iloc[-2]
            previous_close = previous_data['Close']
        else:
            previous_close = latest_data['Close']
        
        current_close = latest_data['Close']
        change = current_close - previous_close
        change_percent = (change / previous_close * 100) if previous_close > 0 else 0
        
        # Obtener información adicional del ticker
        info = ticker.info
        market_cap = info.get('marketCap', 0)
        
        stock_data = {
            "symbol": symbol,
            "timestamp": latest_data.name.date(),
            "open": float(latest_data['Open']),
            "high": float(latest_data['High']),
            "low": float(latest_data['Low']),
            "close": float(current_close),
            "volume": int(latest_data['Volume']),
            "change": round(change, 2),
            "change_percent": round(change_percent, 2),
            "market_cap": market_cap
        }
        
        console.print(f"✅ Datos obtenidos para {symbol}: ${stock_data['close']:.2f} ({stock_data['change_percent']:+.2f}%)")
        return stock_data
        
    except Exception as e:
        console.print(f"❌ Error obteniendo datos para {symbol}: {e}")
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
                    INSERT INTO stock_prices (symbol, timestamp, open, high, low, close, volume, change, change_percent)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, timestamp) DO UPDATE SET
                        open = EXCLUDED.open,
                        high = EXCLUDED.high,
                        low = EXCLUDED.low,
                        close = EXCLUDED.close,
                        volume = EXCLUDED.volume,
                        change = EXCLUDED.change,
                        change_percent = EXCLUDED.change_percent
                """, (
                    stock_data["symbol"],
                    stock_data["timestamp"],
                    stock_data["open"],
                    stock_data["high"],
                    stock_data["low"],
                    stock_data["close"],
                    stock_data["volume"],
                    stock_data["change"],
                    stock_data["change_percent"]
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
    console.print("🚀 [bold green]Obteniendo Datos Reales de Acciones con Yahoo Finance[/bold green]")
    console.print("=" * 70)
    console.print("✅ Yahoo Finance es gratuito y sin límites de rate")
    console.print()
    
    console.print(f"📊 Procesando {len(STOCK_SYMBOLS)} símbolos: {', '.join(STOCK_SYMBOLS)}")
    console.print()
    
    stock_data_list = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Procesando acciones...", total=len(STOCK_SYMBOLS))
        
        for symbol in STOCK_SYMBOLS:
            progress.update(task, description=f"Procesando {symbol}...")
            
            # Obtener datos de la acción
            stock_data = get_stock_data_yahoo_finance(symbol)
            if stock_data:
                stock_data_list.append(stock_data)
            
            # Pausa entre requests para ser respetuoso
            time.sleep(0.5)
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
    console.print(f"📊 Símbolos procesados: {len(STOCK_SYMBOLS)}")
    console.print(f"📈 Datos obtenidos: {len(stock_data_list)}")
    console.print(f"💾 Registros insertados: {inserted_count}")
    
    if stock_data_list:
        console.print("\n📊 Resumen de precios:")
        for stock in stock_data_list:
            console.print(f"   • {stock['symbol']}: ${stock['close']:.2f} ({stock['change_percent']:+.2f}%)")
    
    console.print("\n🌐 Puedes ver los datos en:")
    console.print("   • Frontend: http://localhost:3000")
    console.print("   • Backend API: http://localhost:8000/api/stocks/prices")

if __name__ == "__main__":
    main()
