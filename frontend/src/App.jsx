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
import ChitFund from './pages/ChitFund'
import DailyCollection from './pages/DailyCollection'
import CollectionHistory from './pages/CollectionHistory'
import PaymentCorrection from './pages/PaymentCorrection'
import Reports from './pages/Reports'
import DailyCollectionReport from './pages/reports/DailyCollectionReport'
import ClosureLeaderboardReport from './pages/reports/ClosureLeaderboardReport'
import DailyLeavesReport from './pages/reports/DailyLeavesReport'
import LendingRegistryReport from './pages/reports/LendingRegistryReport'
import PaymentRecordsReport from './pages/reports/PaymentRecordsReport'
import MonthlyAttendanceReport from './pages/reports/MonthlyAttendanceReport'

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
        <Route path="/chit" element={<ChitFund />} />
        <Route path="/collections/daily" element={<DailyCollection />} />
        <Route path="/collections/history" element={<CollectionHistory />} />
        <Route path="/collections/corrections" element={<PaymentCorrection />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/reports/daily-collection" element={<DailyCollectionReport />} />
        <Route path="/reports/closure-leaderboard" element={<ClosureLeaderboardReport />} />
        <Route path="/reports/daily-leaves" element={<DailyLeavesReport />} />
        <Route path="/reports/lending-registry" element={<LendingRegistryReport />} />
        <Route path="/reports/payment-records" element={<PaymentRecordsReport />} />
        <Route path="/reports/monthly-attendance" element={<MonthlyAttendanceReport />} />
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