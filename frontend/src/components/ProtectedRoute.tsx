import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

export default function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="auth-loading"><div className="loading-orb">✦</div><span>Loading your workspace...</span></div>;
  return user ? children : <Navigate to="/login" replace state={{ from: location.pathname }} />;
}
