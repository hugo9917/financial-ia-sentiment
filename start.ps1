Write-Host "🚀 Starting Proyecto Puerta Grande - Financial Data Pipeline" -ForegroundColor Green
Write-Host "================================================================" -ForegroundColor Green

# Check if Docker is installed
try {
    docker --version | Out-Null
    Write-Host "✅ Docker found" -ForegroundColor Green
} catch {
    Write-Host "❌ Docker is not installed. Please install Docker Desktop first." -ForegroundColor Red
    exit 1
}

# Check if Docker Compose is installed
try {
    docker-compose --version | Out-Null
    Write-Host "✅ Docker Compose found" -ForegroundColor Green
} catch {
    Write-Host "❌ Docker Compose is not installed. Please install Docker Compose first." -ForegroundColor Red
    exit 1
}

# Create .env file if it doesn't exist
if (-not (Test-Path ".env")) {
    Write-Host "📝 Creating .env file from env.example..." -ForegroundColor Yellow
    Copy-Item "env.example" ".env"
    Write-Host "✅ .env file created. You can edit it if you need to change configurations." -ForegroundColor Green
}

# Initialize Airflow if it's the first time
if (-not (Test-Path "logs")) {
    Write-Host "🔧 Initializing Airflow..." -ForegroundColor Yellow
    docker-compose --profile init up airflow-init
    Write-Host "✅ Airflow initialized successfully." -ForegroundColor Green
}

# Build the images
Write-Host "🔨 Building Docker images..." -ForegroundColor Yellow
docker-compose build --no-cache

# Start all services
Write-Host "🚀 Starting all services..." -ForegroundColor Yellow
docker-compose up -d

# Wait a moment for services to start
Write-Host "⏳ Waiting for services to start..." -ForegroundColor Yellow
Start-Sleep -Seconds 30

# Check service status
Write-Host "🔍 Checking service status..." -ForegroundColor Yellow
docker-compose ps

Write-Host ""
Write-Host "🎉 Project started successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "📊 Available services:" -ForegroundColor Cyan
Write-Host "   • Frontend: http://localhost:3000" -ForegroundColor White
Write-Host "   • Backend API: http://localhost:8000" -ForegroundColor White
Write-Host "   • Airflow UI: http://localhost:8080 (user: airflow, password: airflow)" -ForegroundColor White
Write-Host "   • PostgreSQL: localhost:5432" -ForegroundColor White
Write-Host "   • Redis: localhost:6379" -ForegroundColor White
Write-Host ""
Write-Host "📋 Useful commands:" -ForegroundColor Cyan
Write-Host "   • View logs: docker-compose logs -f" -ForegroundColor White
Write-Host "   • Stop services: docker-compose down" -ForegroundColor White
Write-Host "   • Restart services: docker-compose restart" -ForegroundColor White
Write-Host "   • Check status: docker-compose ps" -ForegroundColor White
Write-Host ""
Write-Host "🔧 For development:" -ForegroundColor Cyan
Write-Host "   • Code changes are reflected automatically" -ForegroundColor White
Write-Host "   • Logs can be viewed with: docker-compose logs -f service_name" -ForegroundColor White
Write-Host ""