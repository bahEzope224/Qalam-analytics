import React from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import { useApi } from '../hooks/useApi';
import { fetchClients, fetchDomains } from '../services/api';

const statuses = { active: 'Actif', expiring_soon: 'Expire bientôt', expired: 'Expiré', unknown: 'Date inconnue' };
const providers = { godaddy: 'GoDaddy', hostinger: 'Hostinger' };

export default function Domains() {
  const [params, setParams] = useSearchParams();
  const clientId = params.get('client_id') || '';
  const { data: clients, error: clientsError } = useApi(fetchClients, []);
  const { data: domains, loading, error, refetch } = useApi(() => fetchDomains(clientId), [clientId]);
  const names = Object.fromEntries((clients ?? []).map(client => [client.id, client.name]));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100%' }}>
      <Topbar title="Domaines" />
      <main style={{ padding: 'var(--space-8)' }}>
        <h1>Domaines</h1>
        <p style={{ color: 'var(--color-text-secondary)' }}>Inventaire synchronisé depuis les connexions GoDaddy et Hostinger. Les domaines sont en lecture seule.</p>
        <label>Client{' '}
          <select aria-label="Filtrer par client" value={clientId} onChange={event => setParams(event.target.value ? { client_id: event.target.value } : {})}>
            <option value="">Tous les clients</option>
            {(clients ?? []).map(client => <option key={client.id} value={client.id}>{client.name}</option>)}
          </select>
        </label>{' '}
        <button type="button" onClick={refetch}>Actualiser la liste</button>
        {clientsError && <p role="alert">Clients indisponibles : {clientsError}</p>}
        {error && <p role="alert">Domaines indisponibles : {error}</p>}
        {loading ? <p>Chargement…</p> : (
          <div style={{ overflowX: 'auto', marginTop: 'var(--space-5)' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', background: 'var(--color-bg-card)' }}>
              <thead><tr><th>Domaine</th><th>Client</th><th>Fournisseur</th><th>Expiration</th><th>Statut</th><th>Dernière synchronisation</th></tr></thead>
              <tbody>
                {(domains ?? []).map(domain => (
                  <tr key={domain.id}>
                    <td>{domain.name}</td>
                    <td><Link to={`/clients/${domain.client_id}`}>{names[domain.client_id] ?? `Client ${domain.client_id}`}</Link></td>
                    <td>{providers[domain.provider]}</td>
                    <td>{domain.expiration_date ? new Date(`${domain.expiration_date}T12:00:00`).toLocaleDateString('fr-FR') : 'Inconnue'}</td>
                    <td>{statuses[domain.status]}</td>
                    <td>{domain.last_synced_at ? new Date(domain.last_synced_at).toLocaleString('fr-FR') : 'Jamais'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(domains ?? []).length === 0 && <p>Aucun domaine synchronisé.</p>}
          </div>
        )}
      </main>
    </div>
  );
}
