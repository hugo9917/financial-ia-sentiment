import React from 'react';
import { Link } from 'react-router-dom';

const Navbar = ({ apiStatus }) => {
    return (
        <nav className="navbar">
            <div className="navbar-brand">
                <Link to="/">Puerta Grande</Link>
            </div>
            <ul className="navbar-nav">
                <li><Link to="/dashboard">Dashboard</Link></li>
                <li><Link to="/sentiment">Sentiment Analysis</Link></li>
                <li><Link to="/stocks">Stock Prices</Link></li>
                <li><Link to="/correlation">Correlation</Link></li>
                <li><Link to="/news">News</Link></li>
            </ul>
            <div className="api-status">
                Status: <span className={`status-${apiStatus}`}>{apiStatus}</span>
            </div>
        </nav>
    );
};

export default Navbar;
