/**
 * App.jsx — Racine de l'application.
 *
 * Définit le layout principal (Sidebar + contenu) et le routage.
 * Importe les tokens CSS globaux.
 */

import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './auth/AuthContext';
import ProtectedRoute from './auth/ProtectedRoute';
import Sidebar from './components/layout/Sidebar';
import Dashboard  from './pages/Dashboard';
import Overview   from './pages/Overview';
import SiteDetail from './pages/SiteDetail';
import Reports    from './pages/Reports';
import Settings   from './pages/Settings';
import Login      from './pages/Login';
import Clients    from './pages/Clients';
import ClientDetail from './pages/ClientDetail';
import Domains from './pages/Domains';
import './styles/tokens.css';

// Styles globaux inline (reset minimal + animation pulse)
const globalStyle = `
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: var(--font-primary);
    background: var(--color-bg-page);
    color: var(--color-text-primary);
    -webkit-font-smoothing: antialiased;
  }
  @keyframes pulse {
    0%, 100% { opacity: 1; }
    50%       { opacity: 0.4; }
  }
`;

export default function App() {
  return (
    <BrowserRouter>
      {/* Injection styles globaux */}
      <style>{globalStyle}</style>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/*" element={<ProtectedRoute><AuthenticatedLayout /></ProtectedRoute>} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

function AuthenticatedLayout() {
  return (
    <div style={{ display: 'flex', minHeight: '100vh' }}>
      <Sidebar />
      <div style={{
        marginLeft: 'var(--sidebar-width)',
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        minHeight: '100vh',
      }}>
        <Routes>
          <Route path="/"              element={<Dashboard />}  />
          <Route path="/sites/:id"     element={<SiteDetail />} />
          <Route path="/sites"         element={<Overview />}   />
          <Route path="/clients"       element={<Clients />}    />
          <Route path="/clients/:id"   element={<ClientDetail />} />
          <Route path="/domaines"      element={<Domains />} />
          <Route path="/rapports"      element={<Reports />}    />
          <Route path="/parametres"    element={<Settings />}   />
        </Routes>
      </div>
    </div>
  );
}
