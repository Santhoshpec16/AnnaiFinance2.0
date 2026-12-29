import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpen,
  CalendarClock,
  CalendarX2,
  ChartNoAxesCombined,
  ClipboardList,
  Coins,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  ReceiptIndianRupee,
  ShieldCheck,
  TrendingUp,
  Users,
  Wallet,
  X,
} from 'lucide-react'
import { useAuth } from '../../context/useAuth'

const MAIN_NAV = [
  { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
  { label: 'Customers', path: '/customers', icon: Users },
  { label: 'Accounts', path: '/accounts', icon: Layers },
  { label: 'Collections', path: '/collections', icon: Wallet },
  { label: 'Chit Fund', path: '/chit', icon: Coins },
  { label: 'Owners', path: '/owners', icon: ShieldCheck },
]

const REPORTS_NAV = [
  { label: 'All Reports', path: '/reports', icon: ChartNoAxesCombined, exact: true },
  { label: 'Daily Collection', path: '/reports/daily-collection', icon: ReceiptIndianRupee },
  { label: 'Closure Leaderboard', path: '/reports/closure-leaderboard', icon: TrendingUp },
  { label: 'Daily Leaves', path: '/reports/daily-leaves', icon: CalendarX2 },
  { label: 'Lending Registry', path: '/reports/lending-registry', icon: BookOpen },
  { label: 'Payment Records', path: '/reports/payment-records', icon: CalendarClock },
  { label: 'Monthly Attendance', path: '/reports/monthly-attendance', icon: ClipboardList },
]

function isActivePath(currentPath, item) {
  if (item.exact) return currentPath === item.path
  return currentPath === item.path || currentPath.startsWith(`${item.path}/`)
}

export default function AppLayout({ children }) {
  const { owner, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const handleNavigate = (path) => {
    navigate(path)
    setMobileMenuOpen(false)
  }

  const renderNavSection = (title, items) => (
    <div>
      <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
        {title}
      </p>
      <div className="space-y-1">
        {items.map((item) => {
          const Icon = item.icon
          const active = isActivePath(location.pathname, item)
          return (
            <button
              key={item.path}
              type="button"
              onClick={() => handleNavigate(item.path)}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-1.5 text-left text-sm font-medium transition ${
                active
                  ? 'bg-emerald-500/15 text-emerald-300'
                  : 'text-slate-400 hover:bg-slate-800/70 hover:text-white'
              }`}
            >
              <Icon size={17} />
              <span className="truncate">{item.label}</span>
            </button>
          )
        })}
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      {/* Mobile Header */}
      <header className="flex items-center justify-between border-b border-slate-800 px-4 py-3.5 lg:hidden">
        <button
          type="button"
          onClick={() => handleNavigate('/dashboard')}
          className="text-xl font-bold tracking-wide"
        >
          Annai<span className="text-emerald-400">Finance</span>
        </button>

        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          className="flex h-11 w-11 items-center justify-center rounded-lg bg-slate-800 text-slate-200"
          aria-label="Toggle navigation"
        >
          {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>

      <div className="flex min-h-screen">
        {/* Desktop Sidebar */}
        <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-slate-800 bg-slate-900/60 p-4 lg:flex">
          <div className="mb-5 px-2">
            <button
              type="button"
              onClick={() => handleNavigate('/dashboard')}
              className="text-left"
            >
              <h1 className="text-2xl font-bold">
                Annai<span className="text-emerald-400">Finance</span>
              </h1>
              <p className="mt-0.5 text-xs text-slate-500">
                Financial Management System
              </p>
            </button>
          </div>

          <nav className="flex-1 space-y-4 overflow-y-auto pr-1 [scrollbar-color:theme(colors.slate.700)_transparent] [scrollbar-width:thin]">
            {renderNavSection('Main', MAIN_NAV)}
            {renderNavSection('Reports', REPORTS_NAV)}
          </nav>

          <div className="mt-3 border-t border-slate-800 px-2 pt-3">
            <p className="truncate text-sm font-semibold text-white">
              {owner?.full_name}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">Authorized Owner</p>
            <button
              type="button"
              onClick={handleLogout}
              className="mt-2.5 flex items-center gap-2.5 text-sm text-rose-400 transition hover:text-rose-300"
            >
              <LogOut size={16} />
              Logout
            </button>
          </div>
        </aside>

        {/* Main Content */}
        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          {/* Mobile Navigation Drawer */}
          {mobileMenuOpen && (
            <div className="mb-6 space-y-5 rounded-2xl border border-slate-800 bg-slate-900 p-4 lg:hidden">
              {renderNavSection('Main', MAIN_NAV)}
              {renderNavSection('Reports', REPORTS_NAV)}
              <div className="border-t border-slate-800 pt-3">
                <p className="text-sm font-semibold text-white">
                  {owner?.full_name}
                </p>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="mt-2 flex items-center gap-2 text-sm text-rose-400"
                >
                  <LogOut size={16} />
                  Logout
                </button>
              </div>
            </div>
          )}

          {children}
        </main>
      </div>
    </div>
  )
}
