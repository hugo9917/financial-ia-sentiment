import React, { useState, useEffect } from 'react';

const StockPrices = () => {
    const [stocksData, setStocksData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        const fetchStocks = async () => {
            try {
                const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
                const response = await fetch(`${apiUrl}/api/stocks/prices`);
                if (!response.ok) {
                    throw new Error('Failed to fetch stock prices');
                }
                const data = await response.json();
                setStocksData(data);
                setLoading(false);
            } catch (err) {
                console.error('Error fetching stocks:', err);
                setError(err.message);
                setLoading(false);
            }
        };

        fetchStocks();
        const interval = setInterval(fetchStocks, 60000); // 1 minute refresh
        return () => clearInterval(interval);
    }, []);

    if (loading) return <div className="page-loader"><div className="spinner"></div><p>Loading Stock Prices...</p></div>;
    if (error) return <div className="dashboard-error"><h2>Error</h2><p>{error}</p><button onClick={() => window.location.reload()}>Retry</button></div>;

    // La API devuelve todas las observaciones ordenadas por symbol, price_at
    // DESC. Para el overview interesa la más reciente de cada símbolo: la
    // primera aparición de cada uno ya es la última observación.
    const latestBySymbol = [];
    const seen = new Set();
    for (const s of stocksData.stocks) {
        if (!seen.has(s.symbol)) {
            seen.add(s.symbol);
            latestBySymbol.push(s);
        }
    }

    // Guards: change/percent/high/low pueden venir null desde la fuente.
    const money = (v) => (v === null || v === undefined ? '—' : `$${v.toFixed(2)}`);
    const signed = (v, suffix = '') =>
        v === null || v === undefined ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}${suffix}`;
    const changeColor = (v) =>
        v === null || v === undefined ? '#95a5a6' : v >= 0 ? '#2ecc71' : '#e74c3c';

    return (
        <div className="page stocks">
            <h1>Stock Prices</h1>

            <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '15px' }}>
                    <h2>Market Overview</h2>
                    <span style={{ fontSize: '0.9rem', color: '#7f8c8d' }}>
                        Última observación por símbolo · {latestBySymbol.length} símbolos
                    </span>
                </div>

                <div className="table-container" style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: '10px' }}>
                        <thead>
                            <tr style={{ backgroundColor: '#f8f9fa', borderBottom: '2px solid #e9ecef' }}>
                                <th style={{ padding: '12px', textAlign: 'left', color: '#2c3e50' }}>Symbol</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>Price</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>Change</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>% Change</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>Volume</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>High</th>
                                <th style={{ padding: '12px', textAlign: 'right', color: '#2c3e50' }}>Low</th>
                            </tr>
                        </thead>
                        <tbody>
                            {latestBySymbol.map((stock) => (
                                <tr key={stock.symbol} style={{ borderBottom: '1px solid #eee' }}>
                                    <td style={{ padding: '12px', fontWeight: 'bold' }}>{stock.symbol}</td>
                                    <td style={{ padding: '12px', textAlign: 'right' }}>{money(stock.price)}</td>
                                    <td style={{ padding: '12px', textAlign: 'right', color: changeColor(stock.change) }}>
                                        {signed(stock.change)}
                                    </td>
                                    <td style={{ padding: '12px', textAlign: 'right', color: changeColor(stock.change_percent), fontWeight: 'bold' }}>
                                        {signed(stock.change_percent, '%')}
                                    </td>
                                    <td style={{ padding: '12px', textAlign: 'right' }}>{stock.volume.toLocaleString()}</td>
                                    <td style={{ padding: '12px', textAlign: 'right' }}>{money(stock.high)}</td>
                                    <td style={{ padding: '12px', textAlign: 'right' }}>{money(stock.low)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
                {latestBySymbol.length === 0 && <p style={{ textAlign: 'center', marginTop: '20px' }}>No stock data available.</p>}
            </div>
        </div>
    );
};

export default StockPrices;
