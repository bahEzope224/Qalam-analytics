import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { fetchCurrentUser, loginAdmin } from '../services/api';
import {
  AUTH_EXPIRED_EVENT,
  clearSession,
  getSession,
  saveSession,
} from './session';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function restoreSession() {
      if (!getSession()) {
        setLoading(false);
        return;
      }
      try {
        const profile = await fetchCurrentUser();
        if (active) setUser(profile);
      } catch {
        clearSession();
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }

    const handleExpiredSession = () => {
      setUser(null);
      setLoading(false);
    };

    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpiredSession);
    restoreSession();
    return () => {
      active = false;
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpiredSession);
    };
  }, []);

  const value = useMemo(() => ({
    user,
    loading,
    async login(email, password) {
      const tokens = await loginAdmin(email, password);
      saveSession(tokens);
      try {
        const profile = await fetchCurrentUser();
        setUser(profile);
        return profile;
      } catch (error) {
        clearSession();
        throw error;
      }
    },
    logout() {
      clearSession();
      setUser(null);
    },
  }), [loading, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth doit être utilisé dans AuthProvider.');
  return value;
}
