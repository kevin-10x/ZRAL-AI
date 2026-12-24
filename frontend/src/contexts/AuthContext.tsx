import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, type User } from '../services/api';

type AuthContextValue = { user: User | null; loading: boolean; login: (email: string, password: string) => Promise<void>; register: (full_name: string, email: string, password: string) => Promise<void>; logout: () => Promise<void> };
const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!sessionStorage.getItem('zral_access_token')) { setLoading(false); return; }
    api.me().then(setUser).catch(() => sessionStorage.removeItem('zral_access_token')).finally(() => setLoading(false));
  }, []);
  const value = useMemo<AuthContextValue>(() => ({
    user,
    loading,
    async login(email, password) { const token = await api.login({ email, password }); sessionStorage.setItem('zral_access_token', token.access_token); setUser(await api.me()); },
    async register(full_name, email, password) { await api.register({ full_name, email, password }); },
    async logout() { try { if (user) await api.logout(); } finally { sessionStorage.removeItem('zral_access_token'); setUser(null); } },
  }), [loading, user]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}
