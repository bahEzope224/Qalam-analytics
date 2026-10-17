import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Domains from '../pages/Domains';
import HostingConnections from '../components/hosting/HostingConnections';

function reply(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

describe('Domaines et tokens par client', () => {
  it('connecte un fournisseur, masque le token et montre la vérification', async () => {
    const accounts = [];
    const fetch = vi.fn(async (rawUrl, options = {}) => {
      const url = new URL(rawUrl);
      const method = options.method || 'GET';
      if (url.pathname === '/api/v1/clients/7/hosting-accounts' && method === 'GET') return reply([...accounts]);
      if (url.pathname === '/api/v1/clients/7/hosting-accounts' && method === 'POST') {
        const body = JSON.parse(options.body);
        const account = { id: 1, client_id: 7, provider: body.provider, label: body.label,
          status: 'active', domains_count: 1, last_checked_at: '2026-10-15T12:00:00Z' };
        accounts.push(account);
        return reply(account, 201);
      }
      throw new Error(`Unexpected ${method} ${url.pathname}`);
    });
    vi.stubGlobal('fetch', fetch);
    render(<MemoryRouter><HostingConnections clientId={7} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText('Token API'), { target: { value: 'private-token' } });
    fireEvent.click(screen.getByRole('button', { name: 'Connecter' }));
    await screen.findByText(/1 domaine\(s\).*Dernière vérification/);
    expect(screen.getByLabelText('Token API').value).toBe('');
    expect(screen.queryByText('private-token')).toBeNull();
    expect(JSON.parse(fetch.mock.calls.find(([, options]) => options?.method === 'POST')[1].body).api_token).toBe('private-token');
    expect(fetch.mock.calls.every(([url]) => new URL(url).pathname.includes('/clients/7/'))).toBe(true);
  });

  it('affiche les domaines en lecture seule et filtre par client', async () => {
    const fetch = vi.fn(async rawUrl => {
      const url = new URL(rawUrl);
      if (url.pathname === '/api/v1/clients/') return reply([{ id: 1, name: 'Atlas' }, { id: 2, name: 'Rif' }]);
      if (url.pathname === '/api/v1/domains') return reply(url.searchParams.get('client_id') === '2'
        ? [{ id: 20, client_id: 2, name: 'rif.example', provider: 'hostinger', expiration_date: '2026-11-01', status: 'expiring_soon', last_synced_at: '2026-10-15T12:00:00Z' }]
        : [{ id: 10, client_id: 1, name: 'atlas.example', provider: 'godaddy', expiration_date: null, status: 'unknown', last_synced_at: null }]);
      throw new Error(`Unexpected ${url.pathname}`);
    });
    vi.stubGlobal('fetch', fetch);
    render(<MemoryRouter><Domains /></MemoryRouter>);
    await screen.findByText('atlas.example');
    fireEvent.change(screen.getByLabelText('Filtrer par client'), { target: { value: '2' } });
    await screen.findByText('rif.example');
    await waitFor(() => expect(screen.queryByText('atlas.example')).toBeNull());
    expect(screen.getByText('Expire bientôt')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /supprimer|modifier/i })).toBeNull();
  });
});
