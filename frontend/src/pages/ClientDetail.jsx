/**
 * ClientDetail.jsx — Page de détail d'un client.
 *
 * Endpoint : GET /api/clients/:id (ou mock si USE_MOCKS=true dans api.js)
 * Route    : /clients/:id
 *
 * Sections :
 *   1. Informations du client
 *   2. Sites du client (réutilise SiteCard)
 *   3. Compte Google Analytics connecté
 *   4. Comptes d'hébergement connectés
 */

import React from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import SiteCard from '../components/cards/SiteCard';
import StatusBadge from '../components/badges/StatusBadge';
import { useApi } from '../hooks/useApi';
import { fetchClientDetail } from '../services/api';

// ---------------------------------------------------------------------------
// Icônes inline
// ---------------------------------------------------------------------------
const IconArrowLeft = () => (
  <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
    <path strokeLinecap="round" strokeLinejoin="round" d="M10 19l-7-7m0 0l7-7m-7 7h18" />
  </svg>
);

const IconGoogle = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
    <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
    <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
    <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
    <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
  </svg>
);

const IconServer = () => (
  <svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M5 12H3m2 0a9 9 0 1018 0 9 9 0 00-18 0zm0 0a9 9 0 0018 0M12 3v18" />
  </svg>
);

const IconMail = () => (
  <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
    <path strokeLinecap="round" strokeLinejoin="round"
      d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
  </svg>
);

// ---------------------------------------------------------------------------
// Sous-composants
// ---------------------------------------------------------------------------

function SectionCard({ title, icon, children }) {
  return (
    <div style={{
      background: 'var(--color-bg-card)', border: '1px solid var(--color-border)',
      borderRadius: 'var(--radius-lg)', padding: 'var(--space-6)', boxShadow: 'var(--shadow-sm)',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', marginBottom: 'var(--space-5)' }}>
        <span style={{ color: 'var(--color-primary)' }}>{icon}</span>
        <h3 style={{
          margin: 0, fontFamily: 'var(--font-display)',
          fontSize: 'var(--text-lg)', fontWeight: 'var(--weight-semibold)',
          color: 'var(--color-text-primary)',
        }}>
          {title}
        </h3>
      </div>
      {children}
    </div>
  );
}

function InfoRow({ label, value }) {
  return (
    <div style={{
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      padding: 'var(--space-3) 0', borderBottom: '1px solid var(--color-border)',
    }}>
      <span style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>{label}</span>
      <span style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)', fontWeight: 'var(--weight-medium)' }}>
        {value}
      </span>
    </div>
  );
}

function ProviderBadge({ provider }) {
  const colors = {
    godaddy:   { bg: '#E8F4FD', color: '#0074CC', label: 'GoDaddy' },
    hostinger: { bg: '#FFF3E0', color: '#FF6B00', label: 'Hostinger' },
  };
  const cfg = colors[provider] ?? { bg: 'var(--color-bg-page)', color: 'var(--color-text-secondary)', label: provider };
  return (
    <span style={{
      display: 'inline-block', padding: '2px 10px', borderRadius: 'var(--radius-full)',
      background: cfg.bg, color: cfg.color, fontSize: 'var(--text-xs)',
      fontWeight: 'var(--weight-semibold)',
    }}>
      {cfg.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Page principale
// ---------------------------------------------------------------------------

export default function ClientDetail() {
  const { id } = useParams();
  const navigate = useNavigate();

  const { data: client, loading, error } = useApi(
    () => fetchClientDetail(id),
    [id]
  );

  // Adapter les sites pour SiteCard
  const adaptSiteForCard = (site) => ({
    id: site.id,
    name: site.name,
    url: site.url,
    health: site.health_score ?? 0,
    sessions: site.sessions ?? 0,
    change: site.change ?? null,
    status: site.status === 'healthy' ? 'ok'
          : site.status === 'warning' ? 'warn'
          : site.status === 'error' || site.status === 'offline' ? 'error'
          : 'ok',
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Topbar title={loading ? 'Chargement…' : (client?.name ?? 'Client')} />

      <main style={{ padding: 'var(--space-8)', flex: 1 }}>
        {/* Bouton retour */}
        <button
          id="btn-back-clients"
          onClick={() => navigate('/clients')}
          style={{
            display: 'inline-flex', alignItems: 'center', gap: 'var(--space-2)',
            background: 'transparent', border: 'none', cursor: 'pointer',
            color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)',
            marginBottom: 'var(--space-6)', padding: 0,
            transition: 'color var(--transition-fast)',
          }}
          onMouseEnter={e => e.currentTarget.style.color = 'var(--color-primary)'}
          onMouseLeave={e => e.currentTarget.style.color = 'var(--color-text-secondary)'}
        >
          <IconArrowLeft /> Retour aux clients
        </button>

        {/* Erreur */}
        {error && (
          <div style={{
            background: 'var(--color-status-error-bg)', color: 'var(--color-status-error)',
            borderRadius: 'var(--radius-md)', padding: 'var(--space-4)',
            marginBottom: 'var(--space-6)', fontSize: 'var(--text-sm)',
          }}>
            ⚠️ {error}
          </div>
        )}

        {/* Skeleton de chargement */}
        {loading && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
            {[300, 200, 200].map((h, i) => (
              <div key={i} style={{
                height: h, background: 'var(--color-bg-card)', border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-lg)', animation: 'pulse 1.5s ease-in-out infinite',
              }} />
            ))}
          </div>
        )}

        {/* Contenu */}
        {!loading && client && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>

            {/* 1 — Informations du client */}
            <SectionCard title="Informations du client" icon="🏢">
              <div style={{ display: 'flex', flexDirection: 'column' }}>
                <InfoRow label="Nom" value={client.name} />
                <InfoRow
                  label="Email de contact"
                  value={
                    client.contact_email
                      ? (
                        <a href={`mailto:${client.contact_email}`} style={{
                          display: 'inline-flex', alignItems: 'center', gap: 5,
                          color: 'var(--color-primary)', textDecoration: 'none',
                          fontSize: 'var(--text-sm)',
                        }}>
                          <IconMail /> {client.contact_email}
                        </a>
                      )
                      : <span style={{ color: 'var(--color-text-secondary)' }}>Non renseigné</span>
                  }
                />
                <InfoRow
                  label="Client depuis"
                  value={client.created_at
                    ? new Date(client.created_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
                    : '—'}
                />
                <InfoRow label="Nombre de sites" value={`${client.sites?.length ?? 0} site${client.sites?.length !== 1 ? 's' : ''}`} />
              </div>
            </SectionCard>

            {/* 2 — Sites du client */}
            <SectionCard title="Sites web" icon="🌐">
              {client.sites && client.sites.length > 0 ? (
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))',
                  gap: 'var(--space-4)',
                }}>
                  {client.sites.map(site => (
                    <SiteCard
                      key={site.id}
                      site={adaptSiteForCard(site)}
                      onClick={() => navigate(`/sites/${site.id}`)}
                    />
                  ))}
                </div>
              ) : (
                <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', margin: 0 }}>
                  Aucun site n'est encore associé à ce client.
                </p>
              )}
            </SectionCard>

            {/* 3 — Compte Google Analytics */}
            <SectionCard title="Compte Google Analytics" icon={<IconGoogle />}>
              {client.google_account ? (
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <InfoRow label="Email Google" value={client.google_account.google_email} />
                  <InfoRow
                    label="Statut"
                    value={
                      <StatusBadge
                        status={client.google_account.is_active ? 'ok' : 'warn'}
                        label={client.google_account.is_active ? 'Connecté' : 'Token expiré'}
                        size="sm"
                      />
                    }
                  />
                  <InfoRow
                    label="Connecté le"
                    value={new Date(client.google_account.connected_at).toLocaleDateString('fr-FR', {
                      day: 'numeric', month: 'long', year: 'numeric',
                    })}
                  />
                  <InfoRow
                    label="Dernier rafraîchissement"
                    value={client.google_account.last_refreshed_at
                      ? new Date(client.google_account.last_refreshed_at).toLocaleString('fr-FR', {
                          day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
                        })
                      : <span style={{ color: 'var(--color-status-warn)' }}>Jamais rafraîchi</span>
                    }
                  />
                </div>
              ) : (
                <div style={{
                  display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 'var(--space-3)',
                  padding: 'var(--space-6)', textAlign: 'center',
                }}>
                  <span style={{ fontSize: 32 }}>🔗</span>
                  <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', margin: 0 }}>
                    Aucun compte Google Analytics n'est connecté pour ce client.
                  </p>
                  <span style={{
                    display: 'inline-block', padding: 'var(--space-1) var(--space-3)',
                    borderRadius: 'var(--radius-full)', background: 'var(--color-primary-light)',
                    color: 'var(--color-primary)', fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-semibold)',
                  }}>
                    Connexion OAuth — à venir
                  </span>
                </div>
              )}
            </SectionCard>

            {/* 4 — Comptes d'hébergement */}
            <SectionCard title="Comptes d'hébergement" icon={<IconServer />}>
              {client.hosting_accounts && client.hosting_accounts.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                  {client.hosting_accounts.map(account => (
                    <div
                      key={account.id}
                      style={{
                        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                        padding: 'var(--space-4)', borderRadius: 'var(--radius-md)',
                        border: '1px solid var(--color-border)', background: 'var(--color-bg-page)',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                        <ProviderBadge provider={account.provider} />
                        <span style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)' }}>
                          {account.label || account.provider}
                        </span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                        <span style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                          {account.last_checked_at
                            ? `Vérifié ${new Date(account.last_checked_at).toLocaleDateString('fr-FR')}`
                            : 'Non vérifié'}
                        </span>
                        <StatusBadge
                          status={account.status === 'active' ? 'ok' : account.status === 'error' ? 'error' : 'warn'}
                          label={account.status === 'active' ? 'Actif' : account.status === 'error' ? 'Erreur' : 'Révoqué'}
                          size="sm"
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{
                  display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 'var(--space-3)',
                  padding: 'var(--space-6)', textAlign: 'center',
                }}>
                  <span style={{ fontSize: 32 }}>🏠</span>
                  <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', margin: 0 }}>
                    Aucun compte d'hébergement connecté (GoDaddy, Hostinger).
                  </p>
                  <span style={{
                    display: 'inline-block', padding: 'var(--space-1) var(--space-3)',
                    borderRadius: 'var(--radius-full)', background: 'var(--color-primary-light)',
                    color: 'var(--color-primary)', fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-semibold)',
                  }}>
                    Connexion API token — à venir
                  </span>
                </div>
              )}
            </SectionCard>

          </div>
        )}
      </main>
    </div>
  );
}
