import React, { useState, useEffect } from 'react';
import {
    Chart as ChartJS,
    ArcElement,
    CategoryScale,
    LinearScale,
    PointElement,
    LineElement,
    Title,
    Tooltip,
    Legend,
} from 'chart.js';
import { Doughnut, Line } from 'react-chartjs-2';

ChartJS.register(ArcElement, CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend);

const SentimentAnalysis = () => {
    const [summaryData, setSummaryData] = useState(null);
    const [timelineData, setTimelineData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const fetchData = async () => {
            try {
                const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';

                const [summaryRes, timelineRes] = await Promise.all([
                    fetch(`${apiUrl}/api/sentiment/summary`),
                    fetch(`${apiUrl}/api/sentiment/timeline?hours=24`)
                ]);

                if (!summaryRes.ok || !timelineRes.ok) {
                    throw new Error('Failed to fetch sentiment data');
                }

                const summary = await summaryRes.json();
                const timeline = await timelineRes.json();

                setSummaryData(summary);
                setTimelineData(timeline);
                setLoading(false);
            } catch (err) {
                console.error('Error fetching sentiment:', err);
                setError(err.message);
                setLoading(false);
            }
        };

        fetchData();
        const interval = setInterval(fetchData, 60000);
        return () => clearInterval(interval);
    }, []);

    if (loading) return <div className="page-loader"><div className="spinner"></div><p>Loading Sentiment Analysis...</p></div>;
    if (error) return <div className="dashboard-error"><h2>Error</h2><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;

    // La API devuelve {total_news: 0, message} cuando no hay noticias en la
    // ventana. Se muestra ese estado en vez de intentar graficar datos vacíos.
    if (!summaryData || summaryData.total_news === 0) {
        return (
            <div className="page sentiment">
                <h1>Sentiment Analysis</h1>
                <div className="card"><p>Sin noticias en la ventana solicitada.</p></div>
            </div>
        );
    }

    // Data for Doughnut Chart
    const doughnutData = {
        labels: ['Positive', 'Neutral', 'Negative'],
        datasets: [
            {
                data: [summaryData.positive_sentiment, summaryData.neutral_sentiment, summaryData.negative_sentiment],
                backgroundColor: [
                    'rgba(46, 204, 113, 0.8)',
                    'rgba(149, 165, 166, 0.8)',
                    'rgba(231, 76, 60, 0.8)',
                ],
                borderColor: [
                    'rgba(46, 204, 113, 1)',
                    'rgba(149, 165, 166, 1)',
                    'rgba(231, 76, 60, 1)',
                ],
                borderWidth: 1,
            },
        ],
    };

    // Data for Line Chart
    // Reverse timeline to show oldest to newest left to right
    const reversedTimeline = [...timelineData.timeline].reverse();

    const lineData = {
        labels: reversedTimeline.map(item => new Date(item.time_period).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })),
        datasets: [
            {
                label: 'Sentiment Score',
                data: reversedTimeline.map(item => item.sentiment_score),
                borderColor: 'rgb(52, 152, 219)',
                backgroundColor: 'rgba(52, 152, 219, 0.5)',
                tension: 0.4,
            },
        ],
    };

    const lineOptions = {
        responsive: true,
        plugins: {
            legend: {
                position: 'top',
            },
            title: {
                display: true,
                text: 'Sentiment Trend (Last 24 Hours)',
            },
        },
        scales: {
            y: {
                beginAtZero: false,
                title: {
                    display: true,
                    text: 'Sentiment Score (-1 to 1)'
                }
            }
        }
    };

    return (
        <div className="page sentiment">
            <h1>Sentiment Analysis</h1>

            <div className="stats-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '20px', marginBottom: '20px' }}>
                <div className="card">
                    <h2>Current Sentiment Distribution</h2>
                    <div style={{ height: '300px', display: 'flex', justifyContent: 'center' }}>
                        <Doughnut data={doughnutData} options={{ responsive: true, plugins: { legend: { position: 'bottom' } } }} />
                    </div>
                </div>

                <div className="card">
                    <h2>Sentiment Summary</h2>
                    <div style={{ padding: '10px' }}>
                        <p style={{ fontSize: '1.1rem', marginBottom: '10px' }}>
                            <strong>Total News Analyzed:</strong> {summaryData.total_news}
                        </p>
                        <p style={{ fontSize: '1.1rem', marginBottom: '10px' }}>
                            <strong>Average Sentiment:</strong> <span style={{ color: summaryData.average_sentiment_score > 0 ? '#2ecc71' : '#e74c3c', fontWeight: 'bold' }}>{summaryData.average_sentiment_score.toFixed(3)}</span>
                        </p>
                        <p style={{ fontSize: '1.1rem', marginBottom: '10px' }}>
                            <strong>Average Subjectivity:</strong> {summaryData.average_subjectivity?.toFixed(3) ?? '—'}
                        </p>
                        <p style={{ fontSize: '0.9rem', color: '#7f8c8d', marginTop: '20px', lineHeight: '1.5' }}>
                            El sentimiento se mide a nivel mercado: las fuentes publican mayormente
                            noticias generales sin atribución a un ticker, así que se agregan todas
                            juntas en vez de por símbolo.
                        </p>
                    </div>
                </div>
            </div>

            <div className="card">
                <div style={{ height: '400px' }}>
                    <Line options={lineOptions} data={lineData} />
                </div>
            </div>
        </div>
    );
};

export default SentimentAnalysis;
