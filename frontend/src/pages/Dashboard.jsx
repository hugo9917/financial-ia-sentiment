import React, { useState, useEffect } from 'react';

const Dashboard = () => {
    const [stats, setStats] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const fetchStats = async () => {
            try {
                const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
                const response = await fetch(`${apiUrl}/api/dashboard/stats`);
                if (!response.ok) {
                    throw new Error(`API respondió ${response.status}`);
                }
                const data = await response.json();
                setStats(data);
                setError(null);
                setLoading(false);
            } catch (err) {
                console.error('Error fetching stats:', err);
                setError(err.message);
                setLoading(false);
            }
        };

        fetchStats();
        // Refrescar cada 30 segundos
        const interval = setInterval(fetchStats, 30000);
        return () => clearInterval(interval);
    }, []);

    if (loading) return <div className="page-loader"><div className="spinner"></div><p>Loading Dashboard...</p></div>;
    if (error) return <div className="dashboard-error"><h2>Error</h2><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;

    // Formateadores tolerantes a null: la API devuelve null cuando todavía no
    // hay datos suficientes (p. ej. ningún símbolo alcanza la muestra mínima
    // de correlación), y eso hay que mostrarlo como tal, no como cero.
    const fmtSentiment = (v) => (v === null || v === undefined ? '—' : v.toFixed(2));
    const fmtCorrelation = (v) => (v === null || v === undefined ? 'N/D' : v.toFixed(2));
    const fmtDate = (v) => (v ? new Date(v).toLocaleString() : '—');

    const sentimentColor = (v) => {
        if (v === null || v === undefined) return '#95a5a6';
        return v > 0 ? '#2ecc71' : v < 0 ? '#e74c3c' : '#f1c40f';
    };

    return (
        <div className="page dashboard">
            <h1>Financial Sentiment Dashboard</h1>
            <p className="last-updated">Generado: {fmtDate(stats.generated_at)}</p>

            <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '20px', marginTop: '20px' }}>
                <div className="card">
                    <h2>Noticias Analizadas</h2>
                    <p className="stat-value" style={{ fontSize: '2rem', fontWeight: 'bold', color: '#2c3e50' }}>{stats.total_news_analyzed}</p>
                </div>

                <div className="card">
                    <h2>Símbolos Seguidos</h2>
                    <p className="stat-value" style={{ fontSize: '2rem', fontWeight: 'bold', color: '#2c3e50' }}>{stats.total_stocks_tracked}</p>
                </div>

                <div className="card">
                    <h2>Sentimiento Promedio</h2>
                    <p className="stat-value" style={{ fontSize: '2rem', fontWeight: 'bold', color: sentimentColor(stats.average_sentiment) }}>
                        {fmtSentiment(stats.average_sentiment)}
                    </p>
                </div>

                <div className="card">
                    <h2>Correlación Rezagada</h2>
                    <p className="stat-value" style={{ fontSize: '2rem', fontWeight: 'bold', color: '#3498db' }}>
                        {fmtCorrelation(stats.average_lagged_correlation)}
                    </p>
                    <p style={{ fontSize: '0.8rem', color: '#7f8c8d', marginTop: '8px' }}>
                        Sentimiento de la hora previa vs. retorno. Promedio de los símbolos
                        con muestra significativa.
                    </p>
                </div>
            </div>

            <div className="system-status-section" style={{ marginTop: '30px' }}>
                <div className="card">
                    <h2>Frescura de Datos</h2>
                    <div style={{ display: 'flex', gap: '30px', flexWrap: 'wrap' }}>
                        <div className="status-item">
                            <strong>Última noticia: </strong>
                            <span>{fmtDate(stats.last_news_at)}</span>
                        </div>
                        <div className="status-item">
                            <strong>Última hora modelada: </strong>
                            <span>{fmtDate(stats.last_hour_modeled)}</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default Dashboard;
