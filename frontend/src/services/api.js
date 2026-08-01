/**
 * api.js — Client HTTP vers le backend FastAPI.
 *
 * Toutes les requêtes vers /api/* passent par ce module.
 * Centralise la base URL, les headers, et la gestion d'erreurs.
 */

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

/**
 * Wrapper générique autour de fetch.
 * Lance une Error avec le message de l'API en cas de statut non-2xx.
 *
 * @param {string} path   — chemin relatif (ex. "/api/sites/overview")
 * @param {RequestInit} [options] — options fetch standard
 * @returns {Promise<any>} — body JSON parsé
 */
async function request(path, options = {}) {
  const url = `${BASE_URL}${path}`;
  const response = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const err = await response.json();
      message = err.detail ?? err.message ?? message;
    } catch {
      // ignore parse error
    }
    throw new Error(message);
  }

  return response.json();
}

// ---------------------------------------------------------------------------
// Endpoints — Vue d'ensemble
// ---------------------------------------------------------------------------

/**
 * Récupère les données agrégées de tous les sites pour la vue d'ensemble.
 *
 * @param {7|30|90} period — période en jours
 * @returns {Promise<Object[]>} — liste de cartes site
 */
export function fetchOverview(period = 30) {
  return request(`/api/sites/overview?period=${period}`);
}

/**
 * Récupère la liste détaillée des sites (tableau).
 *
 * @param {7|30|90} period — période en jours
 * @returns {Promise<Object[]>} — liste des sites avec KPIs détaillés
 */
export function fetchSitesList(period = 30) {
  return request(`/api/sites/?period=${period}`);
}

// ---------------------------------------------------------------------------
// Endpoints — Détail par site
// ---------------------------------------------------------------------------

/**
 * Récupère les données détaillées d'un site.
 *
 * @param {string|number} siteId — identifiant du site
 * @param {7|30|90} period — période en jours
 */
export function fetchSiteDetail(siteId, period = 30) {
  return request(`/api/sites/${siteId}?period=${period}`);
}

// ---------------------------------------------------------------------------
// Endpoints — Paramètres GA4
// ---------------------------------------------------------------------------

/**
 * Récupère la configuration GA4 courante.
 */
export function fetchGA4Settings() {
  return request('/api/settings/ga4');
}

/**
 * Récupère la liste des sites pour la page de configuration (incluant statut).
 */
export function fetchSettingsSites() {
  return request('/api/settings/sites');
}

/**
 * Enregistre la configuration GA4.
 *
 * @param {Object} payload — corps de la requête
 */
export function saveGA4Settings(payload) {
  return request('/api/settings/ga4', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// Endpoints — Gestion des sites (admin)
// ---------------------------------------------------------------------------

/**
 * Ajoute un nouveau site en base.
 * @param {Object} payload - { name: string, url: string, ga4_property_id: string }
 */
export function addSite(payload) {
  return request('/api/sites/', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * Met à jour un site existant.
 * @param {string|number} siteId - ID du site
 * @param {Object} payload - Données à mettre à jour
 */
export function updateSite(siteId, payload) {
  return request(`/api/sites/${siteId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

/**
 * Supprime un site.
 * @param {string|number} siteId - ID du site à supprimer
 */
export function deleteSite(siteId) {
  // retourne text vide sur un DELETE HTTP 204
  const url = `${BASE_URL}/api/sites/${siteId}`;
  return fetch(url, { method: 'DELETE' }).then(res => {
    if (!res.ok) throw new Error("Erreur de suppression");
    return true;
  });
}

// ---------------------------------------------------------------------------
// Endpoints — Clients
// TODO: Repasser USE_MOCKS à false quand /api/clients sera livré par le backend
// ---------------------------------------------------------------------------

const USE_MOCKS = true;

/** Simule un délai réseau pour tester les états de chargement. */
const delay = (ms = 600) => new Promise(res => setTimeout(res, ms));

const MOCK_CLIENTS = [
  {
    id: 1,
    name: 'Certiskool',
    contact_email: 'contact@certiskool.fr',
    created_at: '2024-03-15T09:00:00Z',
    sites: [
      { id: 1, name: 'Certiskool.fr', url: 'https://certiskool.fr', status: 'healthy', health_score: 92, ga4_property_id: '258493021' },
      { id: 2, name: 'Certiskool Academy', url: 'https://academy.certiskool.fr', status: 'warning', health_score: 67, ga4_property_id: '259100042' },
    ],
    google_account: {
      id: 1,
      google_email: 'analytics@certiskool.fr',
      is_active: true,
      connected_at: '2024-03-15T10:30:00Z',
      last_refreshed_at: '2026-07-28T08:00:00Z',
    },
    hosting_accounts: [
      { id: 1, provider: 'godaddy', label: 'GoDaddy principal', status: 'active', last_checked_at: '2026-07-28T06:00:00Z' },
    ],
  },
  {
    id: 2,
    name: 'Pedagobridge',
    contact_email: 'admin@pedagobridge.com',
    created_at: '2024-05-20T14:00:00Z',
    sites: [
      { id: 3, name: 'Pedagobridge.com', url: 'https://pedagobridge.com', status: 'healthy', health_score: 88, ga4_property_id: '260123456' },
    ],
    google_account: {
      id: 2,
      google_email: 'ga4@pedagobridge.com',
      is_active: true,
      connected_at: '2024-05-21T09:00:00Z',
      last_refreshed_at: '2026-07-27T18:00:00Z',
    },
    hosting_accounts: [
      { id: 2, provider: 'hostinger', label: 'Hostinger plan pro', status: 'active', last_checked_at: '2026-07-28T06:00:00Z' },
    ],
  },
  {
    id: 3,
    name: 'Wyn Agency',
    contact_email: null,
    created_at: '2024-07-01T11:00:00Z',
    sites: [
      { id: 4, name: 'Wyn.ma', url: 'https://wyn.ma', status: 'error', health_score: 31, ga4_property_id: '261987654' },
    ],
    google_account: null,
    hosting_accounts: [],
  },
  {
    id: 4,
    name: 'Feast N Food',
    contact_email: 'hello@feastnfood.com',
    created_at: '2025-01-10T08:00:00Z',
    sites: [
      { id: 5, name: 'Feastnfood.com', url: 'https://feastnfood.com', status: 'healthy', health_score: 79, ga4_property_id: '262345678' },
    ],
    google_account: {
      id: 3,
      google_email: 'admin@feastnfood.com',
      is_active: false,
      connected_at: '2025-01-10T09:00:00Z',
      last_refreshed_at: null,
    },
    hosting_accounts: [
      { id: 3, provider: 'godaddy', label: 'GoDaddy FNF', status: 'error', last_checked_at: '2026-07-20T10:00:00Z' },
    ],
  },
];

/**
 * Récupère la liste de tous les clients.
 * @returns {Promise<Object[]>}
 */
export async function fetchClients() {
  if (USE_MOCKS) {
    await delay();
    return MOCK_CLIENTS;
  }
  return request('/api/clients');
}

/**
 * Récupère les informations détaillées d'un client.
 * @param {string|number} clientId
 * @returns {Promise<Object>}
 */
export async function fetchClientDetail(clientId) {
  if (USE_MOCKS) {
    await delay();
    const client = MOCK_CLIENTS.find(c => c.id === Number(clientId));
    if (!client) throw new Error(`Client #${clientId} introuvable`);
    return client;
  }
  return request(`/api/clients/${clientId}`);
}

/**
 * Crée un nouveau client.
 * @param {{ name: string, contact_email?: string }} payload
 * @returns {Promise<Object>}
 */
export async function addClient(payload) {
  if (USE_MOCKS) {
    await delay(800);
    const newClient = {
      id: MOCK_CLIENTS.length + 1,
      name: payload.name,
      contact_email: payload.contact_email ?? null,
      created_at: new Date().toISOString(),
      sites: [],
      google_account: null,
      hosting_accounts: [],
    };
    MOCK_CLIENTS.push(newClient);
    return newClient;
  }
  return request('/api/clients', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
