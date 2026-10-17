import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import Clients from '../pages/Clients';
import ClientDetail from '../pages/ClientDetail';

function reply(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function renderRoute(element, path, routePath) {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes><Route path={routePath} element={element} /></Routes>
    </MemoryRouter>,
  );
}

describe('Gestion des clients', () => {
  it('crée deux clients, modifie le premier puis supprime le second', async () => {
    const clients = [];
    const fetch = vi.fn(async (rawUrl, options = {}) => {
      const url = new URL(rawUrl);
      const method = options.method || 'GET';
      if (url.pathname === '/api/v1/clients/' && method === 'GET') return reply([...clients]);
      if (url.pathname === '/api/v1/clients/' && method === 'POST') {
        const body = JSON.parse(options.body);
        const created = { id: clients.length + 1, ...body, sites_count: 0 };
        clients.push(created);
        return reply(created, 201);
      }
      if (url.pathname === '/api/v1/clients/1' && method === 'PATCH') {
        Object.assign(clients[0], JSON.parse(options.body));
        return reply(clients[0]);
      }
      if (url.pathname === '/api/v1/clients/2' && method === 'DELETE') {
        clients.splice(1, 1);
        return reply(null, 204);
      }
      throw new Error(`Requête inattendue : ${method} ${url.pathname}`);
    });
    vi.stubGlobal('fetch', fetch);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderRoute(<Clients />, '/clients', '/clients');

    await screen.findByText('Aucun client');
    for (const [name, email] of [['Client Atlas', 'atlas@example.com'], ['Client Rif', 'rif@example.com']]) {
      fireEvent.click(screen.getByRole('button', { name: '+ Ajouter un client' }));
      fireEvent.change(screen.getByLabelText('Nom du client'), { target: { value: name } });
      fireEvent.change(screen.getByLabelText('Email de contact'), { target: { value: email } });
      fireEvent.click(screen.getByRole('button', { name: 'Ajouter', exact: true }));
      await screen.findByText(name);
    }

    fireEvent.click(screen.getByRole('button', { name: 'Modifier Client Atlas' }));
    fireEvent.change(screen.getByLabelText('Nom du client'), { target: { value: 'Client Atlas Digital' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }));
    await screen.findByText('Client Atlas Digital');

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Client Rif' }));
    await waitFor(() => expect(screen.queryByText('Client Rif')).toBeNull());
    expect(clients.map(client => client.name)).toEqual(['Client Atlas Digital']);
  });

  it('réattribue un site à un client puis le détache depuis sa fiche', async () => {
    const clients = [
      { id: 1, name: 'Client Atlas', contact_email: 'atlas@example.com' },
      { id: 2, name: 'Client Rif', contact_email: 'rif@example.com' },
    ];
    const sites = [
      { id: 10, name: 'Atlas Web', url: 'https://atlas.example', status: 'healthy', client_id: 1 },
      { id: 20, name: 'Rif Shop', url: 'https://rif.example', status: 'warning', client_id: 2 },
    ];
    const fetch = vi.fn(async (rawUrl, options = {}) => {
      const url = new URL(rawUrl);
      const method = options.method || 'GET';
      if (url.pathname === '/api/v1/clients/1' && method === 'GET') {
        const owned = sites.filter(site => site.client_id === 1);
        return reply({ ...clients[0], sites_count: owned.length, sites: owned });
      }
      if (url.pathname === '/api/settings/sites' && method === 'GET') return reply([...sites]);
      if (url.pathname === '/api/v1/clients/1/google/accounts' && method === 'GET') return reply([]);
      if (url.pathname === '/api/v1/clients/1/sites/20' && method === 'POST') {
        sites[1].client_id = 1;
        return reply(sites[1]);
      }
      if (url.pathname === '/api/v1/clients/1/sites/20' && method === 'DELETE') {
        sites[1].client_id = null;
        return reply(null, 204);
      }
      throw new Error(`Requête inattendue : ${method} ${url.pathname}`);
    });
    vi.stubGlobal('fetch', fetch);
    renderRoute(<ClientDetail />, '/clients/1', '/clients/:id');

    await screen.findByText('Atlas Web');
    fireEvent.change(screen.getByLabelText('Site à attribuer'), { target: { value: '20' } });
    fireEvent.click(screen.getByRole('button', { name: 'Attribuer' }));
    await screen.findByText('Rif Shop');
    expect(sites[1].client_id).toBe(1);

    fireEvent.click(screen.getByRole('button', { name: 'Détacher Rif Shop' }));
    await waitFor(() => expect(screen.queryByText('Rif Shop')).toBeNull());
    expect(sites[1].client_id).toBeNull();
  });

  it('ouvre le consentement du bon client, choisit son compte et traite une révocation à reprendre', async () => {
    const popup = { location: { href: '' }, close: vi.fn() };
    vi.spyOn(window, 'open').mockReturnValue(popup);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const site = { id: 10, name: 'Atlas Web', url: 'https://atlas.example', status: 'healthy', client_id: 1, google_account_id: null };
    const account = { id: 3, client_id: 1, google_email: 'atlas@gmail.com', is_active: true, token_expires_at: null, last_error: null };
    const fetch = vi.fn(async (rawUrl, options = {}) => {
      const url = new URL(rawUrl);
      const method = options.method || 'GET';
      if (url.pathname === '/api/v1/clients/1' && method === 'GET') return reply({ id: 1, name: 'Client Atlas', sites_count: 1, sites: [{ ...site }] });
      if (url.pathname === '/api/settings/sites') return reply([{ ...site }]);
      if (url.pathname === '/api/v1/clients/1/google/accounts' && method === 'GET') return reply([{ ...account }]);
      if (url.pathname === '/api/v1/clients/1/google/auth-url') return reply({ auth_url: 'https://accounts.google.com/o/oauth2/v2/auth?state=test' });
      if (url.pathname === '/api/sites/10' && method === 'PATCH') {
        Object.assign(site, JSON.parse(options.body));
        return reply(site);
      }
      if (url.pathname === '/api/v1/clients/1/google/accounts/3' && method === 'DELETE') {
        account.is_active = false;
        account.last_error = 'revocation_pending';
        return reply({ detail: 'Révocation Google non confirmée.' }, 502);
      }
      throw new Error(`Requête inattendue : ${method} ${url.pathname}`);
    });
    vi.stubGlobal('fetch', fetch);
    renderRoute(<ClientDetail />, '/clients/1', '/clients/:id');
    await screen.findByRole('option', { name: 'atlas@gmail.com' });

    fireEvent.click(screen.getByRole('button', { name: 'Connecter un compte Google' }));
    await waitFor(() => expect(popup.location.href).toMatch(/^https:\/\/accounts\.google\.com/));
    const authRequest = fetch.mock.calls.find(([url]) => url.includes('/google/auth-url'));
    expect(authRequest[1].credentials).toBe('include');

    fireEvent.change(screen.getByLabelText('Compte Google pour Atlas Web'), { target: { value: '3' } });
    await waitFor(() => expect(site.google_account_id).toBe(3));
    fireEvent.click(screen.getByRole('button', { name: 'Déconnecter' }));
    await screen.findByText('Déconnexion à reprendre');
    expect(screen.getByRole('button', { name: 'Réessayer la déconnexion' })).toBeTruthy();
  });
});
