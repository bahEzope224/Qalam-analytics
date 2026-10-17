/**
 * SiteDetail.jsx — Vue détaillée d'un site (stretch goal).
 *
 * Endpoint : GET /api/sites/:id?period={7|30|90}
 *
 * Affiche : KPIs clés, graphique de trafic, top pages, donut d'acquisition.
 */

import React, { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import Topbar from '../components/layout/Topbar';
import StatCard from '../components/cards/StatCard';
import TrafficLineChart from '../components/charts/TrafficLineChart';
import AcquisitionDonutChart from '../components/charts/AcquisitionDonutChart';
import DataTable from '../components/tables/DataTable';
import { useApi } from '../hooks/useApi';
import { fetchSiteDetail } from '../services/api';

const PAGES_COLUMNS = [
  { key: 'rank',        label: '#',       align: 'center' },
  { key: 'path',        label: 'Page' },
  { key: 'page_views',  label: 'Vues',    align: 'right',
    render: v => v?.toLocaleString('fr-FR') ?? '—' },
  { key: 'traffic_pct', label: '% trafic', align: 'right',
    render: v => v != null ? `${v}%` : '—' },
];

export default function SiteDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [period, setPeriod] = useState(30);

  const { data, loading, error } = useApi(
    () => fetchSiteDetail(id, period),
    [id, period]
  );

  const kpis     = data?.kpis     ?? {};
  // Noms exacts du contrat SiteDetailMetrics, partagé avec les graphiques et le tableau.
  const traffic  = data?.traffic_series      ?? [];
  const pages    = data?.top_pages           ?? [];
  const sources  = data?.acquisition_sources ?? {};
  const siteName = data?.site_name           ?? '…';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <Topbar title={siteName} period={period} onPeriod={setPeriod} />

      <main style={{ padding: 'var(--space-8)', flex: 1 }}>
        {/* Retour */}
        <button
          onClick={() => navigate('/')}
          style={{
            background: 'none', border: 'none', cursor: 'pointer',
            color: 'var(--color-primary)',
            fontSize: 'var(--text-sm)',
            fontWeight: 'var(--weight-medium)',
            marginBottom: 'var(--space-6)',
            padding: 0,
            display: 'flex', alignItems: 'center', gap: 'var(--space-2)',
          }}
        >
          ← Retour à la vue d'ensemble
        </button>

        {error && (
          <div style={{
            background: 'var(--color-status-error-bg)',
            color: 'var(--color-status-error)',
            borderRadius: 'var(--radius-md)',
            padding: 'var(--space-4)',
            marginBottom: 'var(--space-6)',
            fontSize: 'var(--text-sm)',
          }}>
            ⚠️ {error}
          </div>
        )}

        {/* KPIs */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
          gap: 'var(--space-4)',
          marginBottom: 'var(--space-8)',
        }}>
          {/* SiteKPIs expose visites, tendance et rebond ; les taux sont déjà en %. */}
          <StatCard label="Visites totales" value={kpis.total_visits ?? '—'} loading={loading} />
          <StatCard label="Tendance" value={kpis.trend_pct != null ? `${kpis.trend_pct > 0 ? '+' : ''}${kpis.trend_pct.toFixed(1)}%` : '—'} loading={loading} />
          <StatCard label="Taux de rebond" value={kpis.bounce_rate_pct != null ? `${kpis.bounce_rate_pct.toFixed(1)}%` : '—'} loading={loading} />
        </div>

        {/* Graphiques */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: '2fr 1fr',
          gap: 'var(--space-6)',
          marginBottom: 'var(--space-8)',
        }}>
          {/* Trafic */}
          <div style={{
            background: 'var(--color-bg-card)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-6)',
            boxShadow: 'var(--shadow-sm)',
          }}>
            <h3 style={{ margin: '0 0 var(--space-4)', fontSize: 'var(--text-base)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
              Évolution du trafic
            </h3>
            <TrafficLineChart data={traffic} loading={loading} />
          </div>

          {/* Sources d'acquisition */}
          <div style={{
            background: 'var(--color-bg-card)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-6)',
            boxShadow: 'var(--shadow-sm)',
          }}>
            <h3 style={{ margin: '0 0 var(--space-4)', fontSize: 'var(--text-base)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
              Sources d'acquisition
            </h3>
            <AcquisitionDonutChart data={sources} loading={loading} />
          </div>
        </div>

        {/* Top pages */}
        <div style={{
          background: 'var(--color-bg-card)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-lg)',
          padding: 'var(--space-6)',
          boxShadow: 'var(--shadow-sm)',
        }}>
          <h3 style={{ margin: '0 0 var(--space-4)', fontSize: 'var(--text-base)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            Pages les plus visitées
          </h3>
          <DataTable columns={PAGES_COLUMNS} rows={pages} loading={loading} emptyMsg="Aucune page à afficher" />
        </div>
      </main>
    </div>
  );
}
