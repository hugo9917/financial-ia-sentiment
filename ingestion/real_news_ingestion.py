#!/usr/bin/env python3
"""
Script para obtener noticias financieras reales usando NewsAPI.
"""

import requests
import psycopg2
import os
from datetime import datetime
from textblob import TextBlob
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()

# Configuración
# La clave se lee del entorno. Estuvo hardcodeada en este archivo, que vive en
# un repositorio publico: esa clave debe considerarse comprometida y rotarse.
NEWS_API_KEY = os.getenv("NEWS_API_KEY")
PG_HOST = os.getenv("PG_HOST", "db")
PG_DB = os.getenv("PG_DB", "financial_sentiment")
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "password")
PG_PORT = int(os.getenv("PG_PORT", "5432"))

# Símbolos de acciones para buscar noticias
STOCK_SYMBOLS = [
    "AAPL", "GOOGL", "MSFT", "TSLA", "META", "AMZN", "NVDA", "NFLX", "JPM", "JNJ",
    "V", "PG", "UNH", "HD", "MA", "DIS", "PYPL", "BAC", "INTC", "WMT", "PFE", "KO",
    "PEP", "ABT", "TMO", "COST", "AVGO", "DHR", "ACN", "LLY", "VZ", "CMCSA", "ADBE",
    "CRM", "NEE", "TXN", "QCOM", "HON", "UPS", "LOW", "INTU", "SPGI", "ISRG", "GILD",
    "ADI", "MDLZ", "REGN", "BDX", "TJX", "RTX", "ITW", "SYK", "KLAC", "GE", "AMAT",
    "PANW", "MAR", "ORCL", "SNPS", "MCD", "CTAS", "MELI", "PAYX", "CDNS", "MU",
    "CTSH", "MCHP", "ADP", "IDXX", "BIIB", "DXCM"
]

def get_financial_news_for_symbol(symbol):
    """Obtener noticias financieras para un símbolo específico."""
    try:
        # Buscar noticias relacionadas con el símbolo
        url = "https://newsapi.org/v2/everything"
        params = {
            "q": f'"{symbol}" AND (stock OR market OR financial OR earnings OR trading)',
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": 5,  # Máximo 5 noticias por símbolo para no exceder límites
            "apiKey": NEWS_API_KEY,
        }
        
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        if data.get("status") == "ok":
            articles = data.get("articles", [])
            console.print(f"✅ {len(articles)} noticias encontradas para {symbol}")
            return articles
        else:
            console.print(f"⚠️  Error en API para {symbol}: {data.get('message', 'Unknown error')}")
            return []
            
    except requests.RequestException as e:
        console.print(f"❌ Error de conexión para {symbol}: {e}")
        return []
    except Exception as e:
        console.print(f"❌ Error inesperado para {symbol}: {e}")
        return []

def analyze_sentiment(text):
    """Analizar sentimiento del texto."""
    try:
        blob = TextBlob(text)
        return {
            "sentiment_score": blob.sentiment.polarity,
            "sentiment_subjectivity": blob.sentiment.subjectivity
        }
    except:
        return {
            "sentiment_score": 0.0,
            "sentiment_subjectivity": 0.0
        }

def insert_news_to_db(news_data):
    """Insertar noticias en la base de datos."""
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
        for news in news_data:
            try:
                cur.execute("""
                    INSERT INTO news_with_sentiment (title, description, url, published_at, source_name, sentiment_score, sentiment_subjectivity, symbol)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (url) DO NOTHING
                """, (
                    news["title"],
                    news["description"],
                    news["url"],
                    datetime.fromisoformat(news["published_at"].replace('Z', '+00:00')),
                    news["source_name"],
                    news["sentiment_score"],
                    news["sentiment_subjectivity"],
                    news["symbol"]
                ))
                inserted_count += 1
            except Exception as e:
                console.print(f"⚠️  Error insertando noticia: {e}")
                continue
        
        conn.commit()
        cur.close()
        conn.close()
        
        console.print(f"✅ {inserted_count} noticias insertadas en la base de datos")
        return inserted_count
        
    except Exception as e:
        console.print(f"❌ Error conectando a la base de datos: {e}")
        return 0

def main():
    """Función principal."""
    console.print("🚀 [bold green]Obteniendo Noticias Financieras Reales con NewsAPI[/bold green]")
    console.print("=" * 70)
    
    all_news = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Procesando símbolos...", total=len(STOCK_SYMBOLS))
        
        for symbol in STOCK_SYMBOLS:
            progress.update(task, description=f"Procesando {symbol}...")
            
            # Obtener noticias para el símbolo
            articles = get_financial_news_for_symbol(symbol)
            
            for article in articles:
                # Analizar sentimiento
                text = f"{article.get('title', '')} {article.get('description', '')}"
                sentiment = analyze_sentiment(text)
                
                # Preparar datos de la noticia
                news_item = {
                    "title": article.get("title", ""),
                    "description": article.get("description", ""),
                    "url": article.get("url", ""),
                    "published_at": article.get("publishedAt", ""),
                    "source": article.get("source", {}).get("name", ""),
                    "sentiment_score": sentiment["sentiment_score"],
                    "sentiment_subjectivity": sentiment["sentiment_subjectivity"],
                    "symbol": symbol
                }
                
                all_news.append(news_item)
            
            progress.advance(task)
    
    # Insertar noticias en la base de datos
    console.print(f"\n📰 [bold blue]Insertando {len(all_news)} noticias en la base de datos...[/bold blue]")
    inserted_count = insert_news_to_db(all_news)
    
    # Resumen
    console.print("\n" + "=" * 70)
    console.print(f"✅ [bold green]Proceso completado exitosamente![/bold green]")
    console.print(f"📊 Símbolos procesados: {len(STOCK_SYMBOLS)}")
    console.print(f"📰 Noticias obtenidas: {len(all_news)}")
    console.print(f"💾 Noticias insertadas: {inserted_count}")
    console.print("\n🌐 Puedes ver las noticias en:")
    console.print("   • Frontend: http://localhost:3000")
    console.print("   • Backend API: http://localhost:8000/api/news/latest")

if __name__ == "__main__":
    main()
