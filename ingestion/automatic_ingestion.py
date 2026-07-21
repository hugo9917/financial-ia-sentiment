#!/usr/bin/env python3
"""
Script de ingesta automática para el sistema Puerta Grande.
Ejecuta ingesta de precios de acciones y noticias financieras.
"""

import os
import sys
import time
import schedule
import logging
from datetime import datetime
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.table import Table

# Importar módulos de ingesta
from realistic_stock_data import generate_stock_data_for_symbol, insert_stock_data_to_db
from real_news_ingestion import get_financial_news_for_symbol, insert_news_to_db

console = Console()

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('ingestion.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuración
STOCK_SYMBOLS = [
    "AAPL", "GOOGL", "MSFT", "TSLA", "META", "AMZN", "NVDA", "NFLX", "JPM", "JNJ",
    "V", "PG", "UNH", "HD", "MA", "DIS", "PYPL", "BAC", "INTC", "WMT", "PFE", "KO",
    "PEP", "ABT", "TMO", "COST", "AVGO", "DHR", "ACN", "LLY", "VZ", "CMCSA", "ADBE",
    "CRM", "NEE", "TXN", "QCOM", "HON", "UPS", "LOW", "INTU", "SPGI", "ISRG", "GILD",
    "ADI", "MDLZ", "REGN", "BDX", "TJX", "RTX", "ITW", "SYK", "KLAC", "GE", "AMAT",
    "PANW", "MAR", "ORCL", "SNPS", "MCD", "CTAS", "MELI", "PAYX", "CDNS", "MU",
    "CTSH", "MCHP", "ADP", "IDXX", "BIIB", "DXCM"
]

def run_stock_ingestion():
    """Ejecutar ingesta de precios de acciones."""
    console.print(Panel.fit("📈 INGESTA DE PRECIOS DE ACCIONES", style="bold blue"))
    
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            
            task = progress.add_task("Generando datos de acciones...", total=len(STOCK_SYMBOLS))
            
            stock_data_list = []
            successful_symbols = 0
            
            # Datos base para generar precios realistas
            STOCK_DATA = {
                "AAPL": {"base_price": 185.38, "volatility": 0.02},
                "GOOGL": {"base_price": 185.13, "volatility": 0.025},
                "MSFT": {"base_price": 450.00, "volatility": 0.018},
                "TSLA": {"base_price": 185.38, "volatility": 0.04},
                "META": {"base_price": 500.00, "volatility": 0.03}
            }
            
            for symbol in STOCK_SYMBOLS:
                progress.update(task, description=f"Generando datos para {symbol}...")
                
                if symbol in STOCK_DATA:
                    symbol_data = generate_stock_data_for_symbol(symbol, STOCK_DATA[symbol])
                    stock_data_list.extend(symbol_data)
                    successful_symbols += 1
                
                progress.advance(task)
            
            if stock_data_list:
                progress.update(task, description="Insertando datos en base de datos...")
                insert_stock_data_to_db(stock_data_list)
                
                console.print(f"✅ Ingesta de acciones completada: {successful_symbols}/{len(STOCK_SYMBOLS)} símbolos")
                logger.info(f"Stock ingestion completed: {successful_symbols}/{len(STOCK_SYMBOLS)} symbols")
            else:
                console.print("❌ No se generaron datos de acciones")
                logger.warning("No stock data generated")
                
    except Exception as e:
        console.print(f"❌ Error en ingesta de acciones: {e}")
        logger.error(f"Stock ingestion error: {e}")

def run_news_ingestion():
    """Ejecutar ingesta de noticias financieras."""
    console.print(Panel.fit("📰 INGESTA DE NOTICIAS FINANCIERAS", style="bold green"))
    
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            
            task = progress.add_task("Obteniendo noticias...", total=len(STOCK_SYMBOLS))
            
            all_news_data = []
            successful_symbols = 0
            
            for symbol in STOCK_SYMBOLS:
                progress.update(task, description=f"Buscando noticias para {symbol}...")
                
                news_articles = get_financial_news_for_symbol(symbol)
                if news_articles:
                    # Procesar noticias para el símbolo
                    for article in news_articles:
                        news_data = {
                            "title": article.get("title", ""),
                            "description": article.get("description", ""),
                            "url": article.get("url", ""),
                            "published_at": article.get("publishedAt", ""),
                            "source_name": article.get("source", {}).get("name", "Unknown"),
                            "symbol": symbol
                        }
                        all_news_data.append(news_data)
                    
                    successful_symbols += 1
                
                # Pausa para evitar rate limiting
                time.sleep(1)
                progress.advance(task)
            
            if all_news_data:
                progress.update(task, description="Insertando noticias en base de datos...")
                insert_news_to_db(all_news_data)
                
                console.print(f"✅ Ingesta de noticias completada: {len(all_news_data)} noticias de {successful_symbols} símbolos")
                logger.info(f"News ingestion completed: {len(all_news_data)} articles from {successful_symbols} symbols")
            else:
                console.print("❌ No se obtuvieron noticias")
                logger.warning("No news data obtained")
                
    except Exception as e:
        console.print(f"❌ Error en ingesta de noticias: {e}")
        logger.error(f"News ingestion error: {e}")

def run_full_ingestion():
    """Ejecutar ingesta completa de datos."""
    start_time = datetime.now()
    
    console.print(Panel.fit("🚀 INICIANDO INGESTA AUTOMÁTICA", style="bold yellow"))
    console.print(f"⏰ Hora de inicio: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Ejecutar ingesta de acciones
    run_stock_ingestion()
    
    # Pausa entre ingestas
    time.sleep(2)
    
    # Ejecutar ingesta de noticias
    run_news_ingestion()
    
    end_time = datetime.now()
    duration = end_time - start_time
    
    console.print(Panel.fit(f"✅ INGESTA COMPLETADA\n⏱️ Duración: {duration}", style="bold green"))
    logger.info(f"Full ingestion completed in {duration}")

def create_summary_table():
    """Crear tabla de resumen de la ingesta."""
    table = Table(title="📊 RESUMEN DE INGESTA")
    
    table.add_column("Métrica", style="cyan", no_wrap=True)
    table.add_column("Valor", style="magenta")
    
    table.add_row("Símbolos de acciones", str(len(STOCK_SYMBOLS)))
    table.add_row("APIs utilizadas", "Datos realistas, NewsAPI")
    table.add_row("Frecuencia", "Cada hora")
    table.add_row("Logs", "ingestion.log")
    
    return table

def schedule_ingestion():
    """Programar ingesta automática."""
    console.print(Panel.fit("⏰ PROGRAMANDO INGESTA AUTOMÁTICA", style="bold blue"))
    
    # Programar ingesta cada hora
    schedule.every().hour.do(run_full_ingestion)
    
    # Programar ingesta inicial
    schedule.every(1).minutes.do(run_full_ingestion)
    
    console.print("✅ Ingesta programada para ejecutarse cada hora")
    console.print("🔄 Ejecutando ingesta inicial en 1 minuto...")
    
    while True:
        schedule.run_pending()
        time.sleep(60)  # Verificar cada minuto

def main():
    """Función principal."""
    console.print(Panel.fit("🎯 SISTEMA DE INGESTA AUTOMÁTICA - PUERTA GRANDE", style="bold red"))
    
    # Mostrar tabla de resumen
    summary_table = create_summary_table()
    console.print(summary_table)
    
    # Verificar argumentos de línea de comandos
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == "once":
            console.print("🔄 Ejecutando ingesta única...")
            run_full_ingestion()
        elif command == "schedule":
            console.print("⏰ Iniciando ingesta programada...")
            schedule_ingestion()
        elif command == "stocks":
            console.print("📈 Ejecutando solo ingesta de acciones...")
            run_stock_ingestion()
        elif command == "news":
            console.print("📰 Ejecutando solo ingesta de noticias...")
            run_news_ingestion()
        else:
            console.print("❌ Comando no reconocido")
            console.print("Uso: python automatic_ingestion.py [once|schedule|stocks|news]")
    else:
        # Modo interactivo
        console.print("\nSelecciona una opción:")
        console.print("1. Ejecutar ingesta única")
        console.print("2. Iniciar ingesta programada")
        console.print("3. Solo ingesta de acciones")
        console.print("4. Solo ingesta de noticias")
        
        choice = input("\nOpción (1-4): ").strip()
        
        if choice == "1":
            run_full_ingestion()
        elif choice == "2":
            schedule_ingestion()
        elif choice == "3":
            run_stock_ingestion()
        elif choice == "4":
            run_news_ingestion()
        else:
            console.print("❌ Opción no válida")

if __name__ == "__main__":
    main()
