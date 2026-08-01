/**
 * ClientsList.jsx — Liste de tous les clients de l'agence.
 *
 * Endpoint : GET /api/clients (ou mock si USE_MOCKS=true dans api.js)
 * Route    : /clients
 */

import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import DataTable from '../components/tables/DataTable';
import StatusBadge from '../components/badges/StatusBadge';
import { useApi } from '../hooks/useApi';
import { fetchClients, addClient } from '../services/api';

// ---------------------------------------------------------------------------
// Icônes inline
// ---------------------------------------------------------------------------
const IconBuilding = () => (
  <svg width="20" height="20" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
  </svg>
);

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Calcule le statut global d'un client à partir de ses sites. */
function getClientStatus(client) {
  if (!client.sites || client.sites.length === 0) return { status: 'warn', label: 'Aucun site' };
  const hasError   = client.sites.some(s => s.status === 'error' || s.status === 'offline');
  const hasWarning = client.sites.some(s => s.status === 'warning');
  if (hasError)   return { status: 'error', label: 'Erreur' };
  if (hasWarning) return { status: 'warn',  label: 'Attention' };
  return { status: 'ok', label: 'Sain' };
}

/** Badge Google Account */
function GoogleBadge({ account }) {
  if (!account) {
    return (
      <span style={{
        display: 'inline-flex', alignItems: 'center', gap: 5,
        padding: '2px 8px', borderRadius: 'var(--radius-full)',
        background: 'var(--color-bg-page)', color: 'var(--color-text-secondary)',
        fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', whiteSpace: 'nowrap',
      }}>
        Non connecté
      </span>
    );
  }
  return (
    <StatusBadge
      status={account.is_active ? 'ok' : 'warn'}
      label={account.is_active ? 'GA4 connecté' : 'Token expiré'}
      size="sm"
    />
  );
}

/** Badge Hébergeurs */
function HostingBadge({ accounts }) {
  if (!accounts || accounts.length === 0) {
    return (
      <span style={{
        display: 'inline-flex', alignItems: 'center', gap: 5,
        padding: '2px 8px', borderRadius: 'var(--radius-full)',
        background: 'var(--color-bg-page)', color: 'var(--color-text-secondary)',
        fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)',
      }}>
        Aucun
      </span>
    );
  }
  const hasError = accounts.some(a => a.status === 'error');
  return (
    <StatusBadge
      status={hasError ? 'error' : 'ok'}
      label={`${accounts.length} hébergeur${accounts.length > 1 ? 's' : ''}`}
      size="sm"
    />
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function ClientsList() {
  const navigate = useNavigate();
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [newClient, setNewClient]           = useState({ name: '', contact_email: '' });
  const [isAdding, setIsAdding]             = useState(false);

  const { data: clients, loading, error, refetch } = useApi(
    () => fetchClients(),
    []
  );

  const COLUMNS = [
    {
      key: 'name',
      label: 'Client',
      render: (v) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
          <span style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            width: 32, height: 32, borderRadius: 'var(--radius-md)',
            background: 'var(--color-primary-light)', color: 'var(--color-primary)',
          }}>
            <IconBuilding />
          </span>
          <span style={{ fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>{v}</span>
        </div>
      ),
    },
    {
      key: 'sites',
      label: 'Sites',
      render: (v) => (
        <span style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
          {v?.length ?? 0}
          <span style={{ fontWeight: 'var(--weight-regular)', color: 'var(--color-text-secondary)', marginLeft: 4 }}>
            site{v?.length !== 1 ? 's' : ''}
          </span>
        </span>
      ),
    },
    {
      key: '_status',
      label: 'Statut des sites',
      render: (_, row) => {
        const { status, label } = getClientStatus(row);
        return <StatusBadge status={status} label={label} size="sm" />;
      },
    },
    {
      key: 'google_account',
      label: 'Google Analytics',
      render: (v) => <GoogleBadge account={v} />,
    },
    {
      key: 'hosting_accounts',
      label: 'Hébergement',
      render: (v) => <HostingBadge accounts={v} />,
    },
    {
      key: 'created_at',
      label: 'Depuis le',
      render: (v) => v
        ? new Date(v).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
        : '—',
    },
    {
      key: 'actions',
      label: '',
      align: 'right',
      render: (_, row) => (
        <button
          onClick={(e) => { e.stopPropagation(); navigate(`/clients/${row.id}`); }}
          style={{
            background: 'none', border: 'none', cursor: 'pointer',
            fontSize: 'var(--text-lg)', color: 'var(--color-text-secondary)',
            padding: 'var(--space-1) var(--space-2)',
          }}
        >
          ⋮
        </button>
      ),
    },
  ];

  const handleAddClient = async (e) => {
    e.preventDefault();
    setIsAdding(true);
    try {
      await addClient({
        name: newClient.name,
        contact_email: newClient.contact_email || undefined,
      });
      setIsAddModalOpen(false);
      setNewClient({ name: '', contact_email: '' });
      refetch();
    } catch (err) {
      alert(`Erreur lors de l'ajout : ${err.message}`);
    } finally {
      setIsAdding(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Topbar title="Clients" />

      <main style={{ padding: 'var(--space-8)', flex: 1 }}>
        {/* En-tête */}
        <div style={{
          marginBottom: 'var(--space-6)',
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        }}>
          <div>
            <h2 style={{
              fontFamily: 'var(--font-display)',
              fontSize: 'var(--text-2xl)', fontWeight: 'var(--weight-bold)',
              color: 'var(--color-text-primary)', margin: '0 0 var(--space-1)',
            }}>
              Gestion des clients
            </h2>
            <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', margin: 0 }}>
              {clients?.length ?? 0} client{clients?.length !== 1 ? 's' : ''} enregistré{clients?.length !== 1 ? 's' : ''}
            </p>
          </div>
          <button
            id="btn-add-client"
            onClick={() => setIsAddModalOpen(true)}
            style={{
              background: 'var(--color-primary)', color: 'white', border: 'none',
              borderRadius: 'var(--radius-md)', padding: 'var(--space-2) var(--space-4)',
              fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)',
              cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 'var(--space-2)',
              transition: 'background var(--transition-fast)',
            }}
            onMouseEnter={e => e.currentTarget.style.background = 'var(--color-primary-dark)'}
            onMouseLeave={e => e.currentTarget.style.background = 'var(--color-primary)'}
          >
            + Ajouter un client
          </button>
        </div>

        {/* Erreur */}
        {error && (
          <div style={{
            background: 'var(--color-status-error-bg)', color: 'var(--color-status-error)',
            borderRadius: 'var(--radius-md)', padding: 'var(--space-4)',
            marginBottom: 'var(--space-6)', fontSize: 'var(--text-sm)',
          }}>
            ⚠️ Impossible de charger les clients : {error}
          </div>
        )}

        {/* Tableau */}
        <div style={{
          background: 'var(--color-bg-card)', border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-lg)', padding: 'var(--space-6)', boxShadow: 'var(--shadow-sm)',
        }}>
          <DataTable
            columns={COLUMNS}
            rows={clients ?? []}
            loading={loading}
            emptyMsg="Aucun client enregistré — cliquez sur « Ajouter un client » pour commencer."
            onRowClick={(row) => navigate(`/clients/${row.id}`)}
          />
        </div>
      </main>

      {/* Modal Ajout */}
      {isAddModalOpen && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.5)', backdropFilter: 'blur(4px)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 9999,
        }}>
          <form
            id="form-add-client"
            onSubmit={handleAddClient}
            style={{
              background: 'var(--color-bg-card)', border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-lg)', padding: 'var(--space-6)',
              width: 440, maxWidth: '90%',
              display: 'flex', flexDirection: 'column', gap: 'var(--space-4)',
              boxShadow: '0 10px 25px rgba(0,0,0,0.2)',
            }}
          >
            <h3 style={{ margin: 0, color: 'var(--color-text-primary)', fontFamily: 'var(--font-display)' }}>
              Nouveau client
            </h3>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-1)' }}>
              <label style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
                Nom du client *
              </label>
              <input
                id="input-client-name"
                type="text"
                required
                placeholder="ex. Certiskool"
                value={newClient.name}
                onChange={e => setNewClient({ ...newClient, name: e.target.value })}
                style={{
                  padding: 'var(--space-2) var(--space-3)',
                  borderRadius: 'var(--radius-sm)', border: '1px solid var(--color-border)',
                  background: 'var(--color-bg-page)', color: 'var(--color-text-primary)',
                  fontSize: 'var(--text-sm)', outline: 'none',
                }}
              />
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-1)' }}>
              <label style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
                Email de contact (optionnel)
              </label>
              <input
                id="input-client-email"
                type="email"
                placeholder="ex. contact@client.fr"
                value={newClient.contact_email}
                onChange={e => setNewClient({ ...newClient, contact_email: e.target.value })}
                style={{
                  padding: 'var(--space-2) var(--space-3)',
                  borderRadius: 'var(--radius-sm)', border: '1px solid var(--color-border)',
                  background: 'var(--color-bg-page)', color: 'var(--color-text-primary)',
                  fontSize: 'var(--text-sm)', outline: 'none',
                }}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 'var(--space-3)', marginTop: 'var(--space-2)' }}>
              <button
                type="button"
                onClick={() => setIsAddModalOpen(false)}
                style={{
                  background: 'transparent', border: '1px solid var(--color-border)',
                  color: 'var(--color-text-secondary)', padding: 'var(--space-2) var(--space-4)',
                  borderRadius: 'var(--radius-md)', cursor: 'pointer', fontSize: 'var(--text-sm)',
                }}
              >
                Annuler
              </button>
              <button
                id="btn-submit-client"
                type="submit"
                disabled={isAdding}
                style={{
                  background: 'var(--color-primary)', border: 'none', color: 'white',
                  padding: 'var(--space-2) var(--space-4)', borderRadius: 'var(--radius-md)',
                  cursor: 'pointer', fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)',
                  opacity: isAdding ? 0.7 : 1,
                }}
              >
                {isAdding ? 'Création...' : 'Créer le client'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
