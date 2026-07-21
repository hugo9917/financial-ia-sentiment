import React, { useState, useEffect, Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Navbar from './components/Navbar.jsx';
import { NotificationProvider } from './components/NotificationSystem.jsx';
import WebSocketManager from './components/WebSocketManager.jsx';
import RealTimeNotifications from './components/RealTimeNotifications.jsx';
import { AuthProvider } from './contexts/AuthContext';
import './App.css';

// Lazy load all page components for better performance
const Dashboard = lazy(() => import('./pages/Dashboard.jsx'));
const SentimentAnalysis = lazy(() => import('./pages/SentimentAnalysis.jsx'));
const StockPrices = lazy(() => import('./pages/StockPrices.jsx'));
const Correlation = lazy(() => import('./pages/Correlation.jsx'));
const News = lazy(() => import('./pages/News.jsx'));

// Loading component for Suspense fallback
const PageLoader = () => (
  <div className="page-loader">
    <div className="spinner"></div>
    <p>Cargando...</p>
  </div>
);

function App() {
  const [apiStatus, setApiStatus] = useState('checking');

  useEffect(() => {
    // Verificar estado de la API al cargar
    checkApiHealth();
  }, []);

  const checkApiHealth = async () => {
    try {
      const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
      const response = await fetch(`${apiUrl}/health`);
      const data = await response.json();
      setApiStatus(data.status);
    } catch (error) {
      setApiStatus('error');
      console.error('Error checking API health:', error);
    }
  };

  return (
    <Router>
      <AuthProvider>
        <NotificationProvider>
          <WebSocketManager>
            <div className="App">
              <Navbar apiStatus={apiStatus} />
              <main className="main-content">
                <Suspense fallback={<PageLoader />}>
                  <Routes>
                    <Route path="/" element={<Dashboard />} />
                    <Route path="/dashboard" element={<Dashboard />} />
                    <Route path="/sentiment" element={<SentimentAnalysis />} />
                    <Route path="/stocks" element={<StockPrices />} />
                    <Route path="/correlation" element={<Correlation />} />
                    <Route path="/news" element={<News />} />
                  </Routes>
                </Suspense>
              </main>
              <RealTimeNotifications />
            </div>
          </WebSocketManager>
        </NotificationProvider>
      </AuthProvider>
    </Router>
  );
}

export default App; 