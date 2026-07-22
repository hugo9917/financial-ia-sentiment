import React, { useState, useEffect } from 'react';
import {
    Chart as ChartJS,
    CategoryScale,
    LinearScale,
    BarElement,
    Title,
    Tooltip,
    Legend,
} from 'chart.js';
import { Bar } from 'react-chartjs-2';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const Correlation = () => {
    const [correlationData, setCorrelationData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const fetchCorrelation = async () => {
            try {
                const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
                const response = await fetch(`${apiUrl}/api/correlation/analysis`);
                if (!response.ok) {
                    throw new Error(`API respondió ${response.status}`);
                }
                const data = await response.json();
                setCorrelationData(data);
                setError(null);
                setLoading(false);
            } catch (err) {
                console.error('Error fetching correlation:', err);
                setError(err.message);
                setLoading(false);
            }
        };

        fetchCorrelation();
    }, []);

    if (loading) return <div className="page-loader"><div className="spinner"></div><p>Loading Correlation Analysis...</p></div>;
    if (error) return <div className="dashboard-error"><h2>Error</h2><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;

    const rows = correlationData.correlation_analysis || [];

    if (rows.length === 0) {
        return (
            <div className="page correlation">
                <h1>Correlation Analysis</h1>
                <div className="card"><p>Sin datos de correlación disponibles todavía.</p></div>
            </div>
        );
    }

    // Barras por símbolo: contemporánea vs. rezagada. Son dos preguntas
    // distintas — la contemporánea describe, la rezagada es la única con
    // lectura predictiva — así que se grafican lado a lado en vez de mezclarse.
    const labels = rows.map((r) => r.symbol);
    const barData = {
        labels,
        datasets: [
            {
                label: 'Misma hora (descriptiva)',
                data: rows.map((r) => r.correlation_same_hour),
                backgroundColor: 'rgba(149, 165, 166, 0.7)',
            },
            {
                label: 'Rezagada 1h (predictiva)',
                data: rows.map((r) => r.correlation_lagged),
                backgroundColor: 'rgba(52, 152, 219, 0.8)',
            },
        ],
    };

    const options = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: { position: 'top' },
            title: { display: true, text: 'Correlación sentimiento → retorno, por símbolo' },
            tooltip: {
                callbacks: {
                    label: (ctx) => `${ctx.dataset.label}: ${ctx.raw?.toFixed(3) ?? 'N/D'}`,
                },
            },
        },
        scales: {
            y: {
                min: -1,
                max: 1,
                title: { display: true, text: 'Coef. de Pearson' },
            },
        },
    };

    const fmt = (v) => (v === null || v === undefined ? 'N/D' : v.toFixed(3));

    return (
        <div className="page correlation">
            <h1>Correlation Analysis</h1>

            <div className="card" style={{ marginBottom: '20px' }}>
                <p style={{ lineHeight: '1.6', color: '#34495e', margin: 0 }}>
                    Relación entre el sentimiento de las noticias y el retorno del precio.
                    La correlación <strong>rezagada</strong> usa el sentimiento de la hora
                    previa contra el retorno de esta hora: es la única con lectura predictiva.
                    Los símbolos sin muestra suficiente se marcan como no significativos.
                </p>
            </div>

            <div className="card">
                <div style={{ height: '400px' }}>
                    <Bar options={options} data={barData} />
                </div>
            </div>

            <div className="card" style={{ marginTop: '20px' }}>
                <h2>Detalle por símbolo</h2>
                <div className="table-container" style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: '10px' }}>
                        <thead>
                            <tr style={{ backgroundColor: '#f8f9fa', borderBottom: '2px solid #e9ecef' }}>
                                <th style={{ padding: '10px', textAlign: 'left' }}>Símbolo</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>n</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>Misma hora</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>Rezagada</th>
                                <th style={{ padding: '10px', textAlign: 'center' }}>IC 95% (rezagada)</th>
                                <th style={{ padding: '10px', textAlign: 'center' }}>Significativa</th>
                            </tr>
                        </thead>
                        <tbody>
                            {rows.map((r) => {
                                const ci = r.correlation_lagged_ci || [null, null];
                                return (
                                    <tr key={r.symbol} style={{ borderBottom: '1px solid #eee' }}>
                                        <td style={{ padding: '10px', fontWeight: 'bold' }}>{r.symbol}</td>
                                        <td style={{ padding: '10px', textAlign: 'right' }}>{r.n_observations ?? '—'}</td>
                                        <td style={{ padding: '10px', textAlign: 'right' }}>{fmt(r.correlation_same_hour)}</td>
                                        <td style={{ padding: '10px', textAlign: 'right', fontWeight: 'bold', color: '#3498db' }}>{fmt(r.correlation_lagged)}</td>
                                        <td style={{ padding: '10px', textAlign: 'center', color: '#7f8c8d', fontSize: '0.9rem' }}>
                                            [{fmt(ci[0])}, {fmt(ci[1])}]
                                        </td>
                                        <td style={{ padding: '10px', textAlign: 'center' }}>
                                            {r.is_significant
                                                ? <span style={{ color: '#2ecc71', fontWeight: 'bold' }}>✓</span>
                                                : <span style={{ color: '#95a5a6' }}>—</span>}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
                <p style={{ fontSize: '0.85rem', color: '#7f8c8d', marginTop: '12px', lineHeight: '1.5' }}>
                    El intervalo de confianza del 95% (Fisher z) es lo que decide la
                    significancia: si cruza el 0, el coeficiente no se distingue del ruido.
                    Con la muestra actual, ninguna correlación es significativa —
                    la lectura honesta.
                </p>
            </div>
        </div>
    );
};

export default Correlation;
