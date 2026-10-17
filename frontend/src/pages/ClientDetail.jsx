import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import DataTable from '../components/tables/DataTable';
import StatusBadge from '../components/badges/StatusBadge';
import HostingConnections from '../components/hosting/HostingConnections';
import { useApi } from '../hooks/useApi';
import {
  assignSiteToClient, deleteClient, detachSiteFromClient,
  disconnectGoogleAccount, fetchClientDetail, fetchGoogleAccounts,
  fetchGoogleAuthUrl, fetchSettingsSites, isApiOrigin, updateClient, updateSite,
} from '../services/api';

function googleAccountStatus(account) {
  if (!account.is_active) {
    if (account.last_error === 'revocation_pending') return 'Déconnexion à reprendre';
    if (account.last_error === 'provider_revoked') return 'Accès révoqué chez Google';
    return 'Reconnexion requise';
  }
  if (account.last_error === 'refresh_unavailable') return 'Renouvellement temporairement indisponible';
  if (account.token_expires_at && new Date(account.token_expires_at) <= new Date()) {
    return "Jeton expiré — renouvellement automatique à l'utilisation";
  }
  return 'Connecté';
}

export default function ClientDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [selectedSiteId, setSelectedSiteId] = useState('');
  const [actionError, setActionError] = useState('');
  const [busy, setBusy] = useState(false);
  const { data: client, loading, error, refetch } = useApi(() => fetchClientDetail(id), [id]);
  const { data: allSites, refetch: refetchSites } = useApi(fetchSettingsSites, []);
  const { data: googleAccounts, error: accountsError, refetch: refetchAccounts } = useApi(
    () => fetchGoogleAccounts(id), [id],
  );
  const [draft, setDraft] = useState({ name: '', contact_email: '' });
  const [oauthMessage, setOauthMessage] = useState('');

  useEffect(() => {
    function refreshAfterOAuth(event) {
      if (!isApiOrigin(event.origin) || event.data?.type !== 'qalam:google-oauth') return;
      if (String(event.data.clientId) !== String(id)) return;
      setOauthMessage('Compte Google connecté.');
      refetchAccounts();
    }
    // Le focus couvre aussi le retour manuel si le navigateur bloque window.opener.
    const refreshOnFocus = () => refetchAccounts();
    window.addEventListener('message', refreshAfterOAuth);
    window.addEventListener('focus', refreshOnFocus);
    return () => {
      window.removeEventListener('message', refreshAfterOAuth);
      window.removeEventListener('focus', refreshOnFocus);
    };
  }, [id, refetchAccounts]);

  const columns = [
    { key: 'name', label: 'Site' },
    { key: 'url', label: 'URL' },
    { key: 'status', label: 'Statut', render: value => <StatusBadge status={value} /> },
    { key: 'google_account_id', label: 'Compte Google', render: (value, site) => (
      <select
        aria-label={`Compte Google pour ${site.name}`}
        value={value ?? ''}
        disabled={busy}
        onClick={event => event.stopPropagation()}
        onChange={event => handleSelectAccount(site, event.target.value)}
      >
        <option value="">Automatique (premier compte actif)</option>
        {value && !(googleAccounts ?? []).some(account => account.id === value && account.is_active) && (
          <option value={value}>Compte indisponible — reconnecter ou changer</option>
        )}
        {(googleAccounts ?? []).filter(account => account.is_active).map(account => (
          <option key={account.id} value={account.id}>{account.google_email}</option>
        ))}
      </select>
    ) },
    { key: 'actions', label: '', render: (_, site) => (
      <button type="button" aria-label={`Détacher ${site.name}`} onClick={() => handleDetach(site)}>Détacher</button>
    ) },
  ];

  function startEdit() {
    setDraft({ name: client.name, contact_email: client.contact_email || '' });
    setEditing(true);
    setActionError('');
  }

  async function handleUpdate(event) {
    event.preventDefault();
    setBusy(true);
    setActionError('');
    try {
      await updateClient(id, { name: draft.name.trim(), contact_email: draft.contact_email.trim() || null });
      setEditing(false);
      refetch();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleAssign(event) {
    event.preventDefault();
    if (!selectedSiteId) return;
    setBusy(true);
    setActionError('');
    try {
      // POST réattribue également un site qui appartenait à un autre client.
      await assignSiteToClient(id, selectedSiteId);
      setSelectedSiteId('');
      refetch();
      refetchSites();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDetach(site) {
    setBusy(true);
    setActionError('');
    try {
      await detachSiteFromClient(id, site.id);
      refetch();
      refetchSites();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSelectAccount(site, accountId) {
    setBusy(true);
    setActionError('');
    try {
      await updateSite(site.id, { google_account_id: accountId ? Number(accountId) : null });
      refetch();
      refetchSites();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleConnectGoogle() {
    // Ouvrir pendant le clic, avant l'appel réseau, évite le blocage des popups.
    const popup = window.open('', 'qalam-google-oauth', 'popup,width=560,height=720');
    if (!popup) {
      setActionError('Le navigateur a bloqué la fenêtre Google. Autorisez les fenêtres pour cette application.');
      return;
    }
    setBusy(true);
    setActionError('');
    setOauthMessage('');
    try {
      const { auth_url: authUrl } = await fetchGoogleAuthUrl(id);
      popup.location.href = authUrl;
      setOauthMessage('Consentement Google ouvert dans une nouvelle fenêtre.');
    } catch (requestError) {
      popup.close();
      setActionError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnectGoogle(account) {
    if (!window.confirm(`Déconnecter ${account.google_email} de ce client ?`)) return;
    setBusy(true);
    setActionError('');
    try {
      await disconnectGoogleAccount(id, account.id);
      setOauthMessage('Compte Google déconnecté.');
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      // Même en cas d'échec distant, le backend désactive immédiatement le compte.
      refetchAccounts();
      refetch();
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Supprimer le client « ${client.name} » ? Ses sites seront détachés.`)) return;
    try {
      await deleteClient(id);
      navigate('/clients');
    } catch (requestError) {
      setActionError(requestError.message);
    }
  }

  if (loading) return <><Topbar title="Client" /><main style={{ padding: 'var(--space-8)' }}>Chargement…</main></>;
  if (error || !client) return <><Topbar title="Client" /><main style={{ padding: 'var(--space-8)' }} role="alert">Impossible de charger le client : {error}</main></>;

  const selectableSites = (allSites ?? []).filter(site => site.client_id !== Number(id));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100%' }}>
      <Topbar title={client.name} />
      <main style={{ padding: 'var(--space-8)', flex: 1 }}>
        <Link to="/clients">← Retour aux clients</Link>
        <section style={{ marginTop: 'var(--space-5)', padding: 'var(--space-6)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
          {!editing ? (
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 'var(--space-4)', alignItems: 'start' }}>
              <div><h2 style={{ margin: '0 0 var(--space-2)' }}>{client.name}</h2><p style={{ margin: 0 }}>{client.contact_email || 'Aucun email de contact'}</p></div>
              <div style={{ display: 'flex', gap: 'var(--space-2)' }}><button type="button" onClick={startEdit}>Modifier</button><button type="button" onClick={handleDelete}>Supprimer</button></div>
            </div>
          ) : (
            <form onSubmit={handleUpdate} style={{ display: 'grid', gap: 'var(--space-3)', maxWidth: 520 }}>
              <label>Nom <input aria-label="Nom du client" required value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} /></label>
              <label>Email <input aria-label="Email de contact" type="email" value={draft.contact_email} onChange={event => setDraft({ ...draft, contact_email: event.target.value })} /></label>
              <div><button type="button" onClick={() => setEditing(false)}>Annuler</button> <button type="submit" disabled={busy}>Enregistrer</button></div>
            </form>
          )}
        </section>

        {actionError && <p role="alert" style={{ color: 'var(--color-status-error)' }}>{actionError}</p>}

        <section style={{ marginTop: 'var(--space-6)', padding: 'var(--space-6)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-4)', marginBottom: 'var(--space-4)' }}>
            <div>
              <h2 style={{ margin: '0 0 var(--space-1)' }}>Accès Google Analytics</h2>
              <p style={{ margin: 0, color: 'var(--color-text-secondary)' }}>Les comptes affichés appartiennent uniquement à ce client.</p>
            </div>
            <button type="button" onClick={handleConnectGoogle} disabled={busy}>Connecter un compte Google</button>
          </div>
          {accountsError && <p role="alert" style={{ color: 'var(--color-status-error)' }}>Comptes Google indisponibles : {accountsError}</p>}
          {oauthMessage && <p role="status">{oauthMessage}</p>}
          {(googleAccounts ?? []).length === 0 ? <p>Aucun compte Google connecté.</p> : (
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              {googleAccounts.map(account => (
                <article key={account.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 'var(--space-4)', padding: 'var(--space-3)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-md)' }}>
                  <div>
                    <strong>{account.google_email}</strong>
                    <p style={{ margin: 'var(--space-1) 0 0', color: 'var(--color-text-secondary)' }}>{googleAccountStatus(account)}</p>
                  </div>
                  <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
                    {!account.is_active && account.last_error !== 'revocation_pending' && (
                      <button type="button" onClick={handleConnectGoogle} disabled={busy}>Reconnecter</button>
                    )}
                    <button type="button" onClick={() => handleDisconnectGoogle(account)} disabled={busy}>
                      {account.last_error === 'revocation_pending' ? 'Réessayer la déconnexion' : 'Déconnecter'}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <HostingConnections clientId={id} />

        <section style={{ marginTop: 'var(--space-6)', padding: 'var(--space-6)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-lg)', background: 'var(--color-bg-card)' }}>
          <h2 style={{ marginTop: 0 }}>Sites attribués ({client.sites_count})</h2>
          <form onSubmit={handleAssign} style={{ display: 'flex', gap: 'var(--space-3)', marginBottom: 'var(--space-5)' }}>
            <select aria-label="Site à attribuer" value={selectedSiteId} onChange={event => setSelectedSiteId(event.target.value)}>
              <option value="">Sélectionner un site</option>
              {selectableSites.map(site => <option key={site.id} value={site.id}>{site.name}{site.client_id ? ' — réattribuer' : ''}</option>)}
            </select>
            <button type="submit" disabled={!selectedSiteId || busy}>Attribuer</button>
          </form>
          <DataTable columns={columns} rows={client.sites ?? []} emptyMsg="Aucun site attribué" />
        </section>
      </main>
    </div>
  );
}
