/** Session JWT limitée à l'onglet courant du navigateur. */

const SESSION_KEY = 'qalam.auth.session.v1';
export const AUTH_EXPIRED_EVENT = 'qalam:auth-expired';

export function getSession() {
  try {
    const value = JSON.parse(sessionStorage.getItem(SESSION_KEY));
    if (typeof value?.accessToken !== 'string' || typeof value?.refreshToken !== 'string') {
      return null;
    }
    return value;
  } catch {
    return null;
  }
}

export function saveSession(tokens) {
  const session = {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
  };
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return session;
}

export function clearSession({ notify = false } = {}) {
  sessionStorage.removeItem(SESSION_KEY);
  if (notify && typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
  }
}

export function getAccessToken() {
  return getSession()?.accessToken ?? null;
}

export function getRefreshToken() {
  return getSession()?.refreshToken ?? null;
}
