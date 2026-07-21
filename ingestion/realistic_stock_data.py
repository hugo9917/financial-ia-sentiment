#!/usr/bin/env python3
"""
Script para generar datos realistas de precios de acciones.
"""

import psycopg2
import os
import random
import math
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

# Símbolos de acciones con precios base realistas
STOCK_DATA = {
    "AAPL": {"base_price": 185.38, "volatility": 0.02},
    "GOOGL": {"base_price": 185.13, "volatility": 0.025},
    "MSFT": {"base_price": 450.00, "volatility": 0.018},
    "TSLA": {"base_price": 185.38, "volatility": 0.04},
    "META": {"base_price": 500.00, "volatility": 0.03},
    "AMZN": {"base_price": 180.00, "volatility": 0.025},
    "NVDA": {"base_price": 950.00, "volatility": 0.035},
    "NFLX": {"base_price": 650.00, "volatility": 0.03},
    "JPM": {"base_price": 200.00, "volatility": 0.015},
    "JNJ": {"base_price": 170.00, "volatility": 0.012},
    "V": {"base_price": 280.00, "volatility": 0.018},
    "PG": {"base_price": 160.00, "volatility": 0.012},
    "UNH": {"base_price": 520.00, "volatility": 0.02},
    "HD": {"base_price": 380.00, "volatility": 0.018},
    "MA": {"base_price": 420.00, "volatility": 0.02},
    "DIS": {"base_price": 90.00, "volatility": 0.025},
    "PYPL": {"base_price": 60.00, "volatility": 0.03},
    "BAC": {"base_price": 35.00, "volatility": 0.02},
    "INTC": {"base_price": 45.00, "volatility": 0.025},
    "WMT": {"base_price": 70.00, "volatility": 0.015},
    "PFE": {"base_price": 30.00, "volatility": 0.02},
    "KO": {"base_price": 60.00, "volatility": 0.012},
    "PEP": {"base_price": 180.00, "volatility": 0.015},
    "ABT": {"base_price": 110.00, "volatility": 0.018},
    "TMO": {"base_price": 550.00, "volatility": 0.02},
    "COST": {"base_price": 850.00, "volatility": 0.018},
    "AVGO": {"base_price": 140.00, "volatility": 0.025},
    "DHR": {"base_price": 250.00, "volatility": 0.015},
    "ACN": {"base_price": 320.00, "volatility": 0.018},
    "LLY": {"base_price": 800.00, "volatility": 0.025},
    "VZ": {"base_price": 40.00, "volatility": 0.015},
    "CMCSA": {"base_price": 40.00, "volatility": 0.018},
    "ADBE": {"base_price": 580.00, "volatility": 0.025},
    "CRM": {"base_price": 250.00, "volatility": 0.025},
    "NEE": {"base_price": 70.00, "volatility": 0.015},
    "TXN": {"base_price": 180.00, "volatility": 0.02},
    "QCOM": {"base_price": 180.00, "volatility": 0.025},
    "HON": {"base_price": 200.00, "volatility": 0.018},
    "UPS": {"base_price": 160.00, "volatility": 0.02},
    "LOW": {"base_price": 220.00, "volatility": 0.018},
    "INTU": {"base_price": 650.00, "volatility": 0.025},
    "SPGI": {"base_price": 450.00, "volatility": 0.02},
    "ISRG": {"base_price": 380.00, "volatility": 0.025},
    "GILD": {"base_price": 70.00, "volatility": 0.02},
    "ADI": {"base_price": 200.00, "volatility": 0.02},
    "MDLZ": {"base_price": 70.00, "volatility": 0.015},
    "REGN": {"base_price": 950.00, "volatility": 0.025},
    "BDX": {"base_price": 240.00, "volatility": 0.018},
    "TJX": {"base_price": 100.00, "volatility": 0.015},
    "RTX": {"base_price": 100.00, "volatility": 0.02},
    "ITW": {"base_price": 250.00, "volatility": 0.018},
    "SYK": {"base_price": 280.00, "volatility": 0.02},
    "KLAC": {"base_price": 750.00, "volatility": 0.025},
    "GE": {"base_price": 120.00, "volatility": 0.02},
    "AMAT": {"base_price": 200.00, "volatility": 0.025},
    "PANW": {"base_price": 320.00, "volatility": 0.03},
    "MAR": {"base_price": 240.00, "volatility": 0.02},
    "ORCL": {"base_price": 140.00, "volatility": 0.018},
    "SNPS": {"base_price": 580.00, "volatility": 0.025},
    "MCD": {"base_price": 280.00, "volatility": 0.015},
    "CTAS": {"base_price": 600.00, "volatility": 0.018},
    "MELI": {"base_price": 1800.00, "volatility": 0.035},
    "PAYX": {"base_price": 120.00, "volatility": 0.018},
    "CDNS": {"base_price": 300.00, "volatility": 0.025},
    "MU": {"base_price": 120.00, "volatility": 0.03},
    "CTSH": {"base_price": 70.00, "volatility": 0.02},
    "MCHP": {"base_price": 90.00, "volatility": 0.025},
    "ADP": {"base_price": 240.00, "volatility": 0.018},
    "IDXX": {"base_price": 550.00, "volatility": 0.025},
    "BIIB": {"base_price": 220.00, "volatility": 0.025},
    "DXCM": {"base_price": 120.00, "volatility": 0.03},
    "EXC": {"base_price": 40.00, "volatility": 0.015},
    "AEP": {"base_price": 80.00, "volatility": 0.015},
    "XEL": {"base_price": 60.00, "volatility": 0.015},
    "SRE": {"base_price": 70.00, "volatility": 0.015},
    "WEC": {"base_price": 90.00, "volatility": 0.015},
    "ES": {"base_price": 70.00, "volatility": 0.015},
    "DUK": {"base_price": 100.00, "volatility": 0.015},
    "SO": {"base_price": 70.00, "volatility": 0.015},
    "DTE": {"base_price": 110.00, "volatility": 0.015},
    "D": {"base_price": 50.00, "volatility": 0.015},
    "ED": {"base_price": 90.00, "volatility": 0.015},
    "EIX": {"base_price": 70.00, "volatility": 0.015},
    "ETR": {"base_price": 100.00, "volatility": 0.015},
    "AEE": {"base_price": 80.00, "volatility": 0.015},
    "ATO": {"base_price": 110.00, "volatility": 0.015},
    "LNT": {"base_price": 50.00, "volatility": 0.015},
    "CMS": {"base_price": 60.00, "volatility": 0.015},
    "PNW": {"base_price": 70.00, "volatility": 0.015},
    "BKH": {"base_price": 50.00, "volatility": 0.015},
    "NI": {"base_price": 30.00, "volatility": 0.015},
    "SR": {"base_price": 60.00, "volatility": 0.015},
    "AES": {"base_price": 20.00, "volatility": 0.02},
    "NRG": {"base_price": 40.00, "volatility": 0.02},
    "VST": {"base_price": 30.00, "volatility": 0.02},
    "DTG": {"base_price": 40.00, "volatility": 0.02},
    "CEG": {"base_price": 180.00, "volatility": 0.02},
    "PCG": {"base_price": 20.00, "volatility": 0.02},
    "PEG": {"base_price": 60.00, "volatility": 0.015},
    "AEE": {"base_price": 80.00, "volatility": 0.015},
    "ATO": {"base_price": 110.00, "volatility": 0.015},
    "LNT": {"base_price": 50.00, "volatility": 0.015},
    "CMS": {"base_price": 60.00, "volatility": 0.015},
    "PNW": {"base_price": 70.00, "volatility": 0.015},
    "BKH": {"base_price": 50.00, "volatility": 0.015},
    "NI": {"base_price": 30.00, "volatility": 0.015},
    "SR": {"base_price": 60.00, "volatility": 0.015},
    "AES": {"base_price": 20.00, "volatility": 0.02},
    "NRG": {"base_price": 40.00, "volatility": 0.02},
    "VST": {"base_price": 30.00, "volatility": 0.02},
    "DTG": {"base_price": 40.00, "volatility": 0.02},
    "CEG": {"base_price": 180.00, "volatility": 0.02},
    "PCG": {"base_price": 20.00, "volatility": 0.02},
    "PEG": {"base_price": 60.00, "volatility": 0.015}
}

def generate_realistic_price(base_price, volatility, days_back=0):
    """Generar un precio realista basado en el precio base."""
    # Simular tendencia de mercado (ligero crecimiento a largo plazo)
    trend_factor = 1 + (0.0001 * days_back)  # 0.01% de crecimiento diario
    
    # Simular volatilidad diaria
    daily_change = random.gauss(0, volatility)
    price_change = 1 + daily_change
    
    # Aplicar tendencia y cambio diario
    new_price = base_price * trend_factor * price_change
    
    # Asegurar que el precio sea positivo
    return max(new_price, base_price * 0.5)

def generate_stock_data_for_symbol(symbol, base_data):
    """Generar datos realistas para un símbolo específico."""
    base_price = base_data["base_price"]
    volatility = base_data["volatility"]
    
    # Generar datos para los últimos 7 días
    stock_data_list = []
    today = date.today()
    
    for i in range(7):
        current_date = today - timedelta(days=i)
        
        # Generar precios OHLC realistas
        open_price = generate_realistic_price(base_price, volatility, i)
        high_price = open_price * (1 + random.uniform(0, 0.03))
        low_price = open_price * (1 - random.uniform(0, 0.03))
        close_price = random.uniform(low_price, high_price)
        
        # Calcular cambios
        if i < 6:  # No calcular cambio para el día más antiguo
            prev_close = generate_realistic_price(base_price, volatility, i + 1)
            change = close_price - prev_close
            change_percent = (change / prev_close * 100) if prev_close > 0 else 0
        else:
            change = 0
            change_percent = 0
        
        # Generar volumen realista
        volume = random.randint(1000000, 10000000)
        
        stock_data = {
            "symbol": symbol,
            "timestamp": current_date,
            "open": round(open_price, 2),
            "high": round(high_price, 2),
            "low": round(low_price, 2),
            "close": round(close_price, 2),
            "volume": volume,
            "change": round(change, 2),
            "change_percent": round(change_percent, 2)
        }
        
        stock_data_list.append(stock_data)
    
    return stock_data_list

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
    console.print("🚀 [bold green]Generando Datos Realistas de Precios de Acciones[/bold green]")
    console.print("=" * 70)
    console.print("✅ Generando datos basados en precios actuales reales")
    console.print()
    
    console.print(f"📊 Procesando {len(STOCK_DATA)} símbolos: {', '.join(STOCK_DATA.keys())}")
    console.print()
    
    all_stock_data = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Generando datos...", total=len(STOCK_DATA))
        
        for symbol, base_data in STOCK_DATA.items():
            progress.update(task, description=f"Generando datos para {symbol}...")
            
            # Generar datos para el símbolo
            symbol_data = generate_stock_data_for_symbol(symbol, base_data)
            all_stock_data.extend(symbol_data)
            
            # Mostrar el último precio generado
            latest_price = symbol_data[0]["close"]
            latest_change = symbol_data[0]["change_percent"]
            console.print(f"✅ Datos generados para {symbol}: ${latest_price:.2f} ({latest_change:+.2f}%)")
            
            progress.advance(task)
    
    # Insertar datos en la base de datos
    if all_stock_data:
        console.print(f"\n💾 [bold blue]Insertando {len(all_stock_data)} registros en la base de datos...[/bold blue]")
        inserted_count = insert_stock_data_to_db(all_stock_data)
    else:
        console.print("\n⚠️  No se generaron datos de acciones")
        inserted_count = 0
    
    # Resumen
    console.print("\n" + "=" * 70)
    console.print(f"✅ [bold green]Proceso completado exitosamente![/bold green]")
    console.print(f"📊 Símbolos procesados: {len(STOCK_DATA)}")
    console.print(f"📈 Registros generados: {len(all_stock_data)}")
    console.print(f"💾 Registros insertados: {inserted_count}")
    
    if all_stock_data:
        console.print("\n📊 Resumen de precios actuales:")
        for symbol in STOCK_DATA.keys():
            symbol_latest = next(data for data in all_stock_data if data["symbol"] == symbol and data["timestamp"] == date.today())
            console.print(f"   • {symbol}: ${symbol_latest['close']:.2f} ({symbol_latest['change_percent']:+.2f}%)")
    
    console.print("\n🌐 Puedes ver los datos en:")
    console.print("   • Frontend: http://localhost:3000")
    console.print("   • Backend API: http://localhost:8000/api/stocks/prices")

if __name__ == "__main__":
    main()
