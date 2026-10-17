import React, { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(email, password);
      const destination = location.state?.from?.pathname ?? '/';
      navigate(destination, { replace: true });
    } catch (requestError) {
      setError(requestError.message || 'Connexion impossible.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main style={{
      minHeight: '100vh',
      display: 'grid',
      placeItems: 'center',
      padding: 'var(--space-6)',
      background: 'var(--color-bg-page)',
    }}>
      <section style={{
        width: '100%',
        maxWidth: 420,
        padding: 'var(--space-8)',
        background: 'var(--color-bg-card)',
        border: '1px solid var(--color-border)',
        borderRadius: 'var(--radius-xl)',
        boxShadow: 'var(--shadow-lg)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', marginBottom: 'var(--space-8)' }}>
          <div style={{
            width: 44, height: 44, display: 'grid', placeItems: 'center',
            borderRadius: 'var(--radius-md)', background: 'var(--color-primary)', color: '#fff',
            fontFamily: 'var(--font-display)', fontWeight: 'var(--weight-bold)', fontSize: 'var(--text-xl)',
          }}>Q</div>
          <div>
            <h1 style={{ margin: 0, fontSize: 'var(--text-2xl)' }}>Connexion administrateur</h1>
            <p style={{ margin: '4px 0 0', color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)' }}>
              Qalam Analytics
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} style={{ display: 'grid', gap: 'var(--space-4)' }}>
          <label style={{ display: 'grid', gap: 'var(--space-2)', fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)' }}>
            Adresse email
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={event => setEmail(event.target.value)}
              style={inputStyle}
            />
          </label>
          <label style={{ display: 'grid', gap: 'var(--space-2)', fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)' }}>
            Mot de passe
            <input
              type="password"
              autoComplete="current-password"
              required
              minLength={6}
              value={password}
              onChange={event => setPassword(event.target.value)}
              style={inputStyle}
            />
          </label>

          {error && (
            <div role="alert" style={{
              padding: 'var(--space-3)', borderRadius: 'var(--radius-md)',
              color: 'var(--color-status-error)', background: 'var(--color-status-error-bg)',
              fontSize: 'var(--text-sm)',
            }}>
              {error}
            </div>
          )}

          <button type="submit" disabled={submitting} style={{
            marginTop: 'var(--space-2)', padding: 'var(--space-3)', border: 0,
            borderRadius: 'var(--radius-md)', background: 'var(--color-primary)', color: '#fff',
            fontWeight: 'var(--weight-semibold)', cursor: submitting ? 'wait' : 'pointer',
            opacity: submitting ? 0.7 : 1,
          }}>
            {submitting ? 'Connexion…' : 'Se connecter'}
          </button>
        </form>
      </section>
    </main>
  );
}

const inputStyle = {
  width: '100%',
  padding: 'var(--space-3)',
  border: '1px solid var(--color-border)',
  borderRadius: 'var(--radius-md)',
  background: 'var(--color-bg-card)',
  color: 'var(--color-text-primary)',
  font: 'inherit',
};
