import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, ApiError, type User } from '../services/api';

type AuthContextValue = { user: User | null; loading: boolean; sessionUnavailable: boolean; retrySession: () => Promise<void>; login: (email: string, password: string) => Promise<void>; register: (full_name: string, email: string, password: string) => Promise<void>; logout: () => Promise<void> };
const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionUnavailable, setSessionUnavailable] = useState(false);
  const retrySession = useCallback(async () => {
    if (!sessionStorage.getItem('zral_access_token')) {
      setLoading(false); setSessionUnavailable(false); return;
    }
    setLoading(true); setSessionUnavailable(false);
    try {
      setUser(await api.me());
    } catch (error) {
      setUser(null);
      if (error instanceof ApiError && error.status === 401) {
        sessionStorage.removeItem('zral_access_token');
      } else {
        // A weak connection is not proof that the session is invalid.
        setSessionUnavailable(true);
      }
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { void retrySession(); }, [retrySession]);
  const value = useMemo<AuthContextValue>(() => ({
    user,
    loading,
    sessionUnavailable,
    retrySession,
    async login(email, password) { const token = await api.login({ email, password }); sessionStorage.setItem('zral_access_token', token.access_token); setUser(await api.me()); setSessionUnavailable(false); },
    async register(full_name, email, password) { await api.register({ full_name, email, password }); },
    async logout() { try { if (user) await api.logout(); } finally { sessionStorage.removeItem('zral_access_token'); setUser(null); setSessionUnavailable(false); } },
  }), [loading, user, sessionUnavailable, retrySession]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}
