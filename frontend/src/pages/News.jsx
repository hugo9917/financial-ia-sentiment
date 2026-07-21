import React, { useState, useEffect } from 'react';

const News = () => {
    const [newsData, setNewsData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const fetchNews = async () => {
            try {
                const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
                const response = await fetch(`${apiUrl}/api/news/latest?limit=20`);
                if (!response.ok) {
                    throw new Error('Failed to fetch news');
                }
                const data = await response.json();
                setNewsData(data);
                setLoading(false);
            } catch (err) {
                console.error('Error fetching news:', err);
                setError(err.message);
                setLoading(false);
            }
        };

        fetchNews();
    }, []);

    if (loading) return <div className="page-loader"><div className="spinner"></div><p>Loading News...</p></div>;
    if (error) return <div className="dashboard-error"><h2>Error</h2><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;

    const getSentimentColor = (label) => {
        switch (label.toLowerCase()) {
            case 'positive': return '#2ecc71';
            case 'negative': return '#e74c3c';
            default: return '#95a5a6';
        }
    };

    return (
        <div className="page news">
            <h1>Latest Financial News</h1>

            <div className="news-grid" style={{ display: 'grid', gap: '20px' }}>
                {newsData.news.map((item) => (
                    <div key={item.id} className="card news-card" style={{ borderLeft: `5px solid ${getSentimentColor(item.sentiment_label)}` }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '10px' }}>
                            <h3 style={{ margin: 0, color: '#2c3e50', fontSize: '1.2rem' }}>{item.title}</h3>
                            <span style={{
                                backgroundColor: getSentimentColor(item.sentiment_label),
                                color: 'white',
                                padding: '4px 8px',
                                borderRadius: '4px',
                                fontSize: '0.8rem',
                                textTransform: 'uppercase',
                                fontWeight: 'bold'
                            }}>
                                {item.sentiment_label}
                            </span>
                        </div>

                        <div style={{ marginBottom: '10px', fontSize: '0.9rem', color: '#7f8c8d' }}>
                            <span style={{ fontWeight: 'bold' }}>{item.source_name}</span> |
                            <span> {new Date(item.published_at).toLocaleString()}</span>
                            {item.symbol && (
                                <span style={{ marginLeft: '10px' }}>
                                    Symbol: {item.symbol}
                                </span>
                            )}
                        </div>

                        <p style={{ lineHeight: '1.6', color: '#34495e' }}>{item.description}</p>

                        <div style={{ marginTop: '15px' }}>
                            <a href={item.url} target="_blank" rel="noopener noreferrer" style={{ color: '#3498db', textDecoration: 'none', fontWeight: 'bold' }}>
                                Read Full Article →
                            </a>
                        </div>
                    </div>
                ))}
            </div>
            {newsData.news.length === 0 && <p style={{ textAlign: 'center', marginTop: '20px' }}>No news available.</p>}
        </div>
    );
};

export default News;
