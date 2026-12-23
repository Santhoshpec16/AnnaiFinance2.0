import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AuthProvider } from './context/AuthProvider'
import { useAuth } from './context/useAuth'
import ProtectedRoute from './routes/ProtectedRoute'

import Login from './pages/Login'
import Setup from './pages/Setup'
import Dashboard from './pages/Dashboard'
import Owners from './pages/Owners'
import Customers from './pages/Customers'
import Accounts from './pages/Accounts'
import Collections from './pages/Collections'
import DailyCollection from './pages/DailyCollection'
import CollectionHistory from './pages/CollectionHistory'
import PaymentCorrection from './pages/PaymentCorrection'

function AppRoutes() {
  const { isAuthenticated } = useAuth()

  return (
    <Routes>
      <Route
        path="/"
        element={
          <Navigate
            to={isAuthenticated ? '/dashboard' : '/login'}
            replace
          />
        }
      />

      {/* Public routes */}
      <Route path="/login" element={<Login />} />
      <Route path="/setup" element={<Setup />} />

      {/* Protected routes */}
      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/owners" element={<Owners />} />
        <Route path="/customers" element={<Customers />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/collections" element={<Collections />} />
        <Route path="/collections/daily" element={<DailyCollection />} />
        <Route path="/collections/history" element={<CollectionHistory />} />
        <Route path="/collections/corrections" element={<PaymentCorrection />} />
      </Route>

      {/* Fallback route */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App