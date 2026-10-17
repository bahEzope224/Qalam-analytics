/**
 * StatusBadge.jsx — Pastille colorée indiquant l'état d'un site ou d'un service.
 *
 * Props :
 *   status  {'healthy' | 'warning' | 'offline' | 'error' | 'ok' | 'warn'}
 *   label   {string|null}  — texte personnalisé (sinon utilise le label par défaut)
 *   size    {'sm' | 'md'}
 */

import React from 'react';

const STATUS_CONFIG = {
  ok: {
    label: 'Sain',
    color: 'var(--color-status-ok)',
    bg:    'var(--color-status-ok-bg)',
  },
  warn: {
    label: 'À réviser',
    color: 'var(--color-status-warn)',
    bg:    'var(--color-status-warn-bg)',
  },
  error: {
    label: 'Erreur',
    color: 'var(--color-status-error)',
    bg:    'var(--color-status-error-bg)',
  },
  offline: {
    label: 'Hors ligne',
    color: 'var(--color-status-error)',
    bg:    'var(--color-status-error-bg)',
  },
  unknown: {
    label: 'Inconnu',
    color: 'var(--color-text-secondary)',
    bg:    'var(--color-bg-page)',
  },
};

// Accepter les statuts API et conserver les alias utilisés pour la connexion GA4.
const STATUS_ALIASES = { healthy: 'ok', warning: 'warn' };

export default function StatusBadge({ status, label = null, size = 'md' }) {
  // Un statut absent ou inconnu ne doit jamais être présenté comme sain.
  const config = STATUS_CONFIG[STATUS_ALIASES[status] ?? status] ?? STATUS_CONFIG.unknown;
  const text   = label ?? config.label;

  const fontSize = size === 'sm' ? 'var(--text-xs)' : 'var(--text-xs)';
  const padding  = size === 'sm' ? '2px 8px' : '3px 10px';

  return (
    <span style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 6,
      padding,
      borderRadius: 'var(--radius-full)',
      background: config.bg,
      color: config.color,
      fontSize,
      fontWeight: 'var(--weight-semibold)',
      whiteSpace: 'nowrap',
      lineHeight: 1.6,
    }}>
      {/* Pastille */}
      <span style={{
        width: 7, height: 7,
        borderRadius: '50%',
        background: config.color,
        flexShrink: 0,
      }} />
      {text}
    </span>
  );
}
