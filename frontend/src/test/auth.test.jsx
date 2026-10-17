import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { fetchOverview } from '../services/api';
import {
  AUTH_EXPIRED_EVENT,
  getSession,
  saveSession,
} from '../auth/session';

function reply(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  };
}

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/');
});

describe('Protection de l’application', () => {
  it('redirige un visiteur sans session vers le login sans appeler une API métier', async () => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);

    render(<App />);

    expect(await screen.findByRole('heading', { name: 'Connexion administrateur' })).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
  });

  it('connecte l’admin, conserve la session dans l’onglet et ouvre le dashboard', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(reply({
        access_token: 'access-token', refresh_token: 'refresh-token', token_type: 'bearer',
      }))
      .mockResolvedValueOnce(reply({
        id: 1, email: 'admin@example.com', full_name: 'Admin Qalam', is_active: true,
      }))
      .mockResolvedValueOnce(reply([]));
    vi.stubGlobal('fetch', fetch);

    render(<App />);
    fireEvent.change(await screen.findByLabelText('Adresse email'), {
      target: { value: 'admin@example.com' },
    });
    fireEvent.change(screen.getByLabelText('Mot de passe'), {
      target: { value: 'mot-de-passe-admin' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }));

    expect(await screen.findByRole('heading', { name: "Vue d'ensemble des sites" })).toBeTruthy();
    expect(getSession()).toEqual({ accessToken: 'access-token', refreshToken: 'refresh-token' });
    expect(fetch.mock.calls[0][0]).toMatch(/\/api\/v1\/auth\/login$/);
    expect(fetch.mock.calls[0][1].headers.Authorization).toBeUndefined();
    expect(fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer access-token');
    expect(screen.getByText('Admin Qalam')).toBeTruthy();
  });

  it('affiche le message du backend quand les identifiants sont refusés', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({
      detail: 'Email ou mot de passe incorrect.',
    }, 401)));

    render(<App />);
    fireEvent.change(await screen.findByLabelText('Adresse email'), {
      target: { value: 'admin@example.com' },
    });
    fireEvent.change(screen.getByLabelText('Mot de passe'), {
      target: { value: 'mauvais-mot-de-passe' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }));

    expect((await screen.findByRole('alert')).textContent).toContain('Email ou mot de passe incorrect.');
    expect(getSession()).toBeNull();
  });
});

describe('Gestion des erreurs 401', () => {
  it('renouvelle les tokens puis rejoue une seule fois la requête refusée', async () => {
    saveSession({ access_token: 'access-old', refresh_token: 'refresh-old' });
    const fetch = vi.fn()
      .mockResolvedValueOnce(reply({ detail: 'Token expiré.' }, 401))
      .mockResolvedValueOnce(reply({
        access_token: 'access-new', refresh_token: 'refresh-new', token_type: 'bearer',
      }))
      .mockResolvedValueOnce(reply([{ id: 1 }]));
    vi.stubGlobal('fetch', fetch);

    await expect(fetchOverview(30)).resolves.toEqual([{ id: 1 }]);

    expect(fetch).toHaveBeenCalledTimes(3);
    expect(fetch.mock.calls[0][1].headers.Authorization).toBe('Bearer access-old');
    expect(fetch.mock.calls[1][0]).toMatch(/\/api\/v1\/auth\/refresh$/);
    expect(fetch.mock.calls[1][1].headers.Authorization).toBe('Bearer refresh-old');
    expect(fetch.mock.calls[2][1].headers.Authorization).toBe('Bearer access-new');
    expect(getSession()).toEqual({ accessToken: 'access-new', refreshToken: 'refresh-new' });
  });

  it('supprime la session et signale l’expiration quand le refresh est refusé', async () => {
    saveSession({ access_token: 'access-old', refresh_token: 'refresh-old' });
    const expired = vi.fn();
    window.addEventListener(AUTH_EXPIRED_EVENT, expired, { once: true });
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(reply({ detail: 'Token expiré.' }, 401))
      .mockResolvedValueOnce(reply({ detail: 'Refresh token invalide.' }, 401)));

    await expect(fetchOverview(30)).rejects.toMatchObject({
      status: 401,
      message: 'Votre session a expiré. Reconnectez-vous.',
    });

    expect(getSession()).toBeNull();
    expect(expired).toHaveBeenCalledOnce();
  });

  it('restaure une session valide au rechargement de la page', async () => {
    saveSession({ access_token: 'access-token', refresh_token: 'refresh-token' });
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(reply({
        id: 1, email: 'admin@example.com', full_name: 'Admin Qalam', is_active: true,
      }))
      .mockResolvedValueOnce(reply([])));

    render(<App />);

    expect(await screen.findByRole('heading', { name: "Vue d'ensemble des sites" })).toBeTruthy();
    await waitFor(() => expect(screen.queryByText('Vérification de la session…')).toBeNull());
  });
});
