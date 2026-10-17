import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import Dashboard from '../pages/Dashboard';
import Overview from '../pages/Overview';
import SiteDetail from '../pages/SiteDetail';
import SiteCard from '../components/cards/SiteCard';
import StatusBadge from '../components/badges/StatusBadge';
import fixture from '../../../tests/fixtures/api_contracts.json';

// Vérifier les données transmises aux graphiques sans dépendre du layout SVG de jsdom.
vi.mock('../components/charts/TrafficLineChart', () => ({
  default: ({ data }) => <output data-testid="traffic">{JSON.stringify(data)}</output>,
}));
vi.mock('../components/charts/AcquisitionDonutChart', () => ({
  default: ({ data }) => <output data-testid="sources">{JSON.stringify(data)}</output>,
}));

function reply(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function renderPage(element, path = '/sites', routePath = path) {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes><Route path={routePath} element={element} /></Routes>
    </MemoryRouter>
  );
}

describe('Contrats API avec une réponse de référence commune au backend', () => {
  it('alimente les cartes avec santé, visites et tendance et recharge la période', async () => {
    const fetch = vi.fn().mockResolvedValue(reply([fixture.card]));
    vi.stubGlobal('fetch', fetch);
    renderPage(<Dashboard />, '/');
    await screen.findByText('Site de recette');
    expect(screen.getByText('72%')).toBeTruthy();
    expect(screen.getByText(/^1\s800$/)).toBeTruthy();
    expect(screen.getByText('↑ 12.5%')).toBeTruthy();
    expect(screen.getByText('À réviser')).toBeTruthy();
    expect(fetch.mock.calls[0][0]).toMatch(/\/api\/sites\/overview\?period=30$/);
    fireEvent.click(screen.getByRole('button', { name: '7 j' }));
    await waitFor(() => expect(fetch.mock.calls.at(-1)[0]).toMatch(/period=7$/));
  });

  it('affiche un trafic nul et une tendance négative sans les remplacer', () => {
    render(<SiteCard site={{ ...fixture.card, total_visits: 0, trend_pct: -4.1 }} />);
    expect(screen.getByText('0')).toBeTruthy();
    expect(screen.getByText('↓ 4.1%')).toBeTruthy();
  });

  it('affiche les unités du tableau sans multiplier le rebond par 100', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply([fixture.site])));
    renderPage(<Overview />);
    await screen.findByText('Site de recette');
    expect(screen.getByText('34.2%')).toBeTruthy();
    expect(screen.getByText('2m 14s')).toBeTruthy();
    expect(screen.getByText('À réviser')).toBeTruthy();
  });

  it('distingue les valeurs nulles des métriques égales à zéro', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply([
      { ...fixture.site, total_visits: 0, bounce_rate_pct: 0, avg_session_duration_seconds: 0 },
      { ...fixture.site, id: 2, name: 'Sans métriques', total_visits: null, bounce_rate_pct: null, avg_session_duration_seconds: null },
    ])));
    renderPage(<Overview />);
    await screen.findByText('Sans métriques');
    expect(screen.getByText('0')).toBeTruthy();
    expect(screen.getByText('0.0%')).toBeTruthy();
    expect(screen.getByText('0m 00s')).toBeTruthy();
    expect(screen.getAllByText('--')).toHaveLength(3);
  });

  it('garde visible un site créé avant la connexion Google', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply([{
      ...fixture.site, name: 'deep-ml.com', client_id: 1,
      ga4_error: 'reconnect_required', total_visits: null,
      bounce_rate_pct: null, avg_session_duration_seconds: null,
    }])));
    renderPage(<Overview />);
    await screen.findByText('deep-ml.com');
    const link = screen.getByRole('link', { name: 'Connexion Google requise' });
    expect(link.getAttribute('href')).toBe('/clients/1');
  });

  it('alimente le titre, les KPI, les pages et les deux graphiques du détail', async () => {
    const fetch = vi.fn().mockResolvedValue(reply(fixture.detail));
    vi.stubGlobal('fetch', fetch);
    renderPage(<SiteDetail />, '/sites/1', '/sites/:id');
    // Le paramètre id doit être extrait par React Router comme dans l'application.
    await screen.findByRole('heading', { name: 'Site de recette' });
    expect(screen.getByText(/^1\s800$/)).toBeTruthy();
    expect(screen.getByText('+12.5%')).toBeTruthy();
    expect(screen.getByText('34.2%')).toBeTruthy();
    expect(screen.getByText('/accueil')).toBeTruthy();
    expect(screen.getByText('900')).toBeTruthy();
    expect(screen.getByText('50%')).toBeTruthy();
    expect(JSON.parse(screen.getByTestId('traffic').textContent)).toEqual(fixture.detail.traffic_series);
    expect(JSON.parse(screen.getByTestId('sources').textContent)).toEqual(fixture.detail.acquisition_sources);
    fireEvent.click(screen.getByRole('button', { name: '90 j' }));
    await waitFor(() => expect(fetch.mock.calls.at(-1)[0]).toMatch(/\/api\/sites\/1\?period=90$/));
  });
});

describe('Badges', () => {
  it.each([
    ['healthy', 'Sain', 'ok'], ['warning', 'À réviser', 'warn'],
    ['offline', 'Hors ligne', 'error'], ['error', 'Erreur', 'error'],
    ['ok', 'Sain', 'ok'], ['warn', 'À réviser', 'warn'],
  ])('traduit %s avec le libellé et la couleur attendus', (status, label, color) => {
    const { container } = render(<StatusBadge status={status} />);
    expect(screen.getByText(label)).toBeTruthy();
    expect(container.firstChild.style.color).toBe(`var(--color-status-${color})`);
  });

  it.each(['unexpected', undefined])('ne présente pas un statut inconnu comme sain (%s)', status => {
    render(<StatusBadge status={status} />);
    expect(screen.getByText('Inconnu')).toBeTruthy();
    expect(screen.queryByText('Sain')).toBeNull();
  });
});

// Exécuter le vrai formulaire et le vrai client HTTP, seul fetch est simulé.
async function submitNewSite(clientId = '') {
  await screen.findByText('Site de recette');
  fireEvent.click(screen.getByRole('button', { name: '+ Ajouter un site' }));
  const fields = screen.getAllByRole('textbox');
  fireEvent.change(fields[0], { target: { value: 'Nouveau site' } });
  fireEvent.change(fields[1], { target: { value: 'https://nouveau.example' } });
  fireEvent.change(fields[2], { target: { value: '987654321' } });
  if (clientId) {
    await screen.findByRole('option', { name: 'Client recette' });
    fireEvent.change(screen.getByLabelText('Client'), { target: { value: String(clientId) } });
  }
  fireEvent.click(screen.getByRole('button', { name: 'Ajouter', exact: true }));
}

describe('Ajout puis rafraîchissement', () => {
  it('recharge après HTTP 201 et affiche le nouveau site sans fausse alerte', async () => {
    const added = { ...fixture.site, id: 2, name: 'Nouveau site' };
    const fetch = vi.fn()
      .mockResolvedValueOnce(reply([fixture.site]))
      .mockResolvedValueOnce(reply([{ id: 4, name: 'Client recette' }]))
      .mockResolvedValueOnce(reply(added, 201))
      .mockResolvedValueOnce(reply([fixture.site, added]));
    vi.stubGlobal('fetch', fetch);
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {});
    renderPage(<Overview />);
    await submitNewSite(4);
    await screen.findByText('Nouveau site');
    expect(fetch).toHaveBeenCalledTimes(4);
    expect(fetch.mock.calls[2][1].method).toBe('POST');
    expect(JSON.parse(fetch.mock.calls[2][1].body)).toEqual({
      name: 'Nouveau site', url: 'https://nouveau.example', ga4_property_id: '987654321', client_id: 4,
    });
    expect(fetch.mock.calls[3][0]).toMatch(/\/api\/sites\/\?period=30$/);
    expect(screen.queryByText('Ajouter un nouveau site')).toBeNull();
    expect(alert).not.toHaveBeenCalled();
  });

  it('affiche une erreur de lecture distincte si le rafraîchissement échoue après création', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(reply([fixture.site]))
      .mockResolvedValueOnce(reply([]))
      .mockResolvedValueOnce(reply(fixture.site, 201))
      .mockResolvedValueOnce(reply({ detail: 'Lecture indisponible' }, 503)));
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {});
    renderPage(<Overview />);
    await submitNewSite();
    await screen.findByText(/Impossible de charger les données : Lecture indisponible/);
    expect(screen.queryByText('Ajouter un nouveau site')).toBeNull();
    expect(alert).not.toHaveBeenCalled();
  });

  it.each([
    [409, { detail: 'Ce site existe déjà.' }, 'Ce site existe déjà.'],
    [422, { detail: [{ msg: 'Champ obligatoire' }] }, 'Champ obligatoire'],
  ])('signale un vrai refus HTTP %s sans recharger ni fermer le formulaire', async (status, body, message) => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(reply([fixture.site]))
      .mockResolvedValueOnce(reply([]))
      .mockResolvedValueOnce(reply(body, status));
    vi.stubGlobal('fetch', fetch);
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {});
    renderPage(<Overview />);
    await submitNewSite();
    await waitFor(() => expect(alert).toHaveBeenCalledWith(`Erreur lors de l'ajout : ${message}`));
    expect(screen.getByText('Ajouter un nouveau site')).toBeTruthy();
    expect(fetch).toHaveBeenCalledTimes(3);
  });
});
