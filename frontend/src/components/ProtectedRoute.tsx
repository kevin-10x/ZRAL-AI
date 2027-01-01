import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

export default function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading, sessionUnavailable, retrySession } = useAuth();
  const location = useLocation();
  if (loading) return <div className="auth-loading"><div className="loading-orb">✦</div><span>Loading your workspace...</span></div>;
  if (sessionUnavailable && !user) return <div className="auth-loading"><p>Connection interrupted. Sign-in could not be checked; your session was retained.</p><button className="secondary-button" onClick={() => void retrySession()}>Retry connection</button></div>;
  return user ? children : <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
}
