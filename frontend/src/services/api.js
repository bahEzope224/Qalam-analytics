/**
 * api.js — Client HTTP vers le backend FastAPI.
 *
 * Toutes les requêtes vers /api/* passent par ce module.
 * Centralise la base URL, les headers, et la gestion d'erreurs.
 */

import {
  clearSession,
  getAccessToken,
  getRefreshToken,
  saveSession,
} from '../auth/session';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';
let refreshPromise = null;

export class ApiError extends Error {
  constructor(message, status, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function errorFromResponse(response) {
  let detail = null;
  let message = `HTTP ${response.status}`;
  try {
    const body = await response.json();
    detail = body.detail ?? body.message ?? null;
    // FastAPI renvoie une liste pour les erreurs de validation (HTTP 422).
    message = Array.isArray(detail)
      ? detail.map(item => item.msg).join(' ; ')
      : detail ?? message;
  } catch {
    // Une réponse non JSON conserve le message HTTP générique.
  }
  return new ApiError(message, response.status, detail);
}

async function refreshSession() {
  if (refreshPromise) return refreshPromise;
  const refreshToken = getRefreshToken();
  if (!refreshToken) throw new ApiError('Session expirée.', 401);

  refreshPromise = fetch(`${BASE_URL}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${refreshToken}` },
  }).then(async response => {
    if (!response.ok) throw await errorFromResponse(response);
    const tokens = await response.json();
    saveSession(tokens);
    return tokens;
  }).finally(() => {
    refreshPromise = null;
  });

  return refreshPromise;
}

/**
 * Wrapper générique autour de fetch.
 * Lance une Error avec le message de l'API en cas de statut non-2xx.
 *
 * @param {string} path   — chemin relatif (ex. "/api/sites/overview")
 * @param {RequestInit} [options] — options fetch standard
 * @returns {Promise<any>} — body JSON parsé
 */
export async function request(path, options = {}, config = {}) {
  const { authenticate = true, retry401 = true } = config;
  const url = `${BASE_URL}${path}`;
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  };
  const accessToken = authenticate ? getAccessToken() : null;
  if (accessToken && !headers.Authorization) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401 && authenticate && retry401) {
      try {
        await refreshSession();
        // Une seule répétition empêche une boucle si le nouveau token est refusé.
        return request(path, options, { authenticate, retry401: false });
      } catch {
        clearSession({ notify: true });
        throw new ApiError('Votre session a expiré. Reconnectez-vous.', 401);
      }
    }
    const error = await errorFromResponse(response);
    if (response.status === 401 && authenticate) clearSession({ notify: true });
    throw error;
  }

  if (response.status === 204) return null;
  return response.json();
}

// ---------------------------------------------------------------------------
// Endpoints — Authentification
// ---------------------------------------------------------------------------

export function loginAdmin(email, password) {
  return request('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  }, { authenticate: false, retry401: false });
}

export function fetchCurrentUser() {
  return request('/api/v1/auth/me');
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
export function fetchOverview(period = 30, clientId = null, sortBy = 'trafic') {
  const params = new URLSearchParams({ period: String(period) });
  if (clientId !== null && clientId !== '') params.set('client_id', String(clientId));
  if (sortBy !== 'trafic') params.set('sort_by', sortBy);
  return request(`/api/sites/overview?${params.toString()}`);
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
  return request(`/api/sites/${siteId}`, { method: 'DELETE' }).then(() => true);
}

// ---------------------------------------------------------------------------
// Endpoints — Gestion des clients et de leurs sites
// ---------------------------------------------------------------------------

export function fetchClients(search = '') {
  const params = new URLSearchParams({ limit: '100' });
  if (search.trim()) params.set('search', search.trim());
  return request(`/api/v1/clients/?${params.toString()}`);
}

export function fetchClientDetail(clientId) {
  return request(`/api/v1/clients/${clientId}`);
}

export function createClient(payload) {
  return request('/api/v1/clients/', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateClient(clientId, payload) {
  return request(`/api/v1/clients/${clientId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteClient(clientId) {
  return request(`/api/v1/clients/${clientId}`, { method: 'DELETE' });
}

export function assignSiteToClient(clientId, siteId) {
  return request(`/api/v1/clients/${clientId}/sites/${siteId}`, { method: 'POST' });
}

export function detachSiteFromClient(clientId, siteId) {
  return request(`/api/v1/clients/${clientId}/sites/${siteId}`, { method: 'DELETE' });
}

export function fetchGoogleAccounts(clientId) {
  return request(`/api/v1/clients/${clientId}/google/accounts`);
}

export function fetchGoogleAuthUrl(clientId) {
  // Le backend dépose une preuve HttpOnly liée au state ; elle doit traverser CORS.
  return request(`/api/v1/clients/${clientId}/google/auth-url`, { credentials: 'include' });
}

export function disconnectGoogleAccount(clientId, accountId) {
  return request(`/api/v1/clients/${clientId}/google/accounts/${accountId}`, { method: 'DELETE' });
}

export function isApiOrigin(origin) {
  return origin === new URL(BASE_URL, window.location.origin).origin;
}

// Les tokens sont envoyés uniquement lors de leur création ou remplacement.
export function fetchHostingAccounts(clientId) {
  return request(`/api/v1/clients/${clientId}/hosting-accounts`);
}

export function createHostingAccount(clientId, payload) {
  return request(`/api/v1/clients/${clientId}/hosting-accounts`, {
    method: 'POST', body: JSON.stringify(payload),
  });
}

export function replaceHostingToken(clientId, accountId, payload) {
  return request(`/api/v1/clients/${clientId}/hosting-accounts/${accountId}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  });
}

export function syncHostingAccount(clientId, accountId) {
  return request(`/api/v1/clients/${clientId}/hosting-accounts/${accountId}/sync`, { method: 'POST' });
}

export function removeHostingAccount(clientId, accountId) {
  return request(`/api/v1/clients/${clientId}/hosting-accounts/${accountId}`, { method: 'DELETE' });
}

export function fetchDomains(clientId = '') {
  const params = clientId ? `?client_id=${encodeURIComponent(clientId)}` : '';
  return request(`/api/v1/domains${params}`);
}
