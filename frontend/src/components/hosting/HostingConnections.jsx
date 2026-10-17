import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApi } from '../../hooks/useApi';
import {
  createHostingAccount, fetchHostingAccounts, removeHostingAccount,
  replaceHostingToken, syncHostingAccount,
} from '../../services/api';

const providerName = { godaddy: 'GoDaddy', hostinger: 'Hostinger' };
const statusText = { active: 'Connecté', error: 'Vérification en échec', revoked: 'Jeton refusé ou accès insuffisant' };

export default function HostingConnections({ clientId }) {
  const { data: accounts, error, refetch } = useApi(() => fetchHostingAccounts(clientId), [clientId]);
  const [provider, setProvider] = useState('godaddy');
  const [label, setLabel] = useState('');
  const [token, setToken] = useState('');
  const [replacementId, setReplacementId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [actionError, setActionError] = useState('');

  async function run(action) {
    setBusy(true);
    setActionError('');
    setMessage('');
    try {
      const result = await action();
      refetch();
      setMessage(result?.sync_error || (result?.status === 'active' ? 'Domaines synchronisés.' : 'Connexion retirée.'));
      return true;
    } catch (requestError) {
      setActionError(requestError.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (!token.trim()) return;
    const payload = { label: label.trim() || null, api_token: token.trim() };
    const ok = await run(() => replacementId
      ? replaceHostingToken(clientId, replacementId, payload)
      : createHostingAccount(clientId, { ...payload, provider }));
    // Effacer immédiatement le secret du formulaire, même en cas d'échec réseau.
    setToken('');
    if (ok) { setReplacementId(null); setLabel(''); }
  }

  return (
    <section style={{ marginTop: 'var(--space-6)', padding: 'var(--space-6)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
      <h2 style={{ marginTop: 0 }}>Connexions domaines</h2>
      <p style={{ color: 'var(--color-text-secondary)' }}>Ajoutez un jeton de lecture pour synchroniser les domaines de ce client. Le jeton ne sera plus affiché.</p>
      <form onSubmit={submit} style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-3)', alignItems: 'end', margin: 'var(--space-4) 0' }}>
        {!replacementId && <label>Fournisseur <select value={provider} onChange={event => setProvider(event.target.value)}><option value="godaddy">GoDaddy</option><option value="hostinger">Hostinger</option></select></label>}
        <label>Libellé <input value={label} onChange={event => setLabel(event.target.value)} maxLength={255} /></label>
        <label>Token API <input aria-label="Token API" type="password" autoComplete="new-password" required value={token} onChange={event => setToken(event.target.value)} /></label>
        <button type="submit" disabled={busy}>{replacementId ? 'Remplacer le token' : 'Connecter'}</button>
        {replacementId && <button type="button" onClick={() => { setReplacementId(null); setToken(''); setLabel(''); }}>Annuler</button>}
      </form>
      {error && <p role="alert">Connexions indisponibles : {error}</p>}
      {actionError && <p role="alert">{actionError}</p>}
      {message && <p role="status">{message}</p>}
      {(accounts ?? []).length === 0 ? <p>Aucune connexion.</p> : (accounts ?? []).map(account => (
        <article key={account.id} style={{ borderTop: '1px solid var(--color-border)', padding: 'var(--space-3) 0' }}>
          <strong>{providerName[account.provider]}{account.label ? ` — ${account.label}` : ''}</strong>
          <p>{statusText[account.status]} · {account.domains_count} domaine(s) · Dernière vérification : {account.last_checked_at ? new Date(account.last_checked_at).toLocaleString('fr-FR') : 'jamais'}</p>
          <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
            <button type="button" disabled={busy} onClick={() => run(() => syncHostingAccount(clientId, account.id))}>Vérifier et synchroniser</button>
            <button type="button" disabled={busy} onClick={() => { setReplacementId(account.id); setLabel(account.label ?? ''); setToken(''); }}>Remplacer le token</button>
            <button type="button" disabled={busy} onClick={() => { if (window.confirm('Retirer cette connexion et ses domaines synchronisés ?')) run(() => removeHostingAccount(clientId, account.id)); }}>Retirer</button>
          </div>
        </article>
      ))}
      <p><Link to={`/domaines?client_id=${clientId}`}>Voir les domaines de ce client</Link></p>
    </section>
  );
}
