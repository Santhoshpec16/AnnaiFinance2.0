import { useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  Wallet,
  HandCoins,
  Users,
  CalendarDays,
  ChartNoAxesCombined,
  ShieldCheck,
  Settings,
  LogOut,
  Menu,
  X,
  LockKeyhole,
  Layers,
} from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../context/useAuth'

const modules = [
  {
    title: 'Dashboard',
    description: 'Business overview and key figures',
    icon: LayoutDashboard,
    color: 'text-blue-400',
    active: false,
  },
  {
    title: 'Collection',
    description: 'Record daily customer payments',
    icon: Wallet,
    color: 'text-emerald-400',
    active: true,
    path: '/collections',
  },
  {
    title: 'Lending',
    description: 'Create and manage loan cycles',
    icon: HandCoins,
    color: 'text-purple-400',
    active: false,
  },
  {
    title: 'Customers',
    description: 'Customer and account details',
    icon: Users,
    color: 'text-orange-400',
    active: true,
    path: '/customers',
  },
  {
    title: 'Accounts',
    description: 'Manage customer lending accounts',
    icon: Layers,
    color: 'text-indigo-400',
    active: true,
    path: '/accounts',
  },
  {
    title: 'Holidays',
    description: 'Manage holidays and leaves',
    icon: CalendarDays,
    color: 'text-yellow-400',
    active: false,
  },
  {
    title: 'Reports',
    description: 'Collection and lending history',
    icon: ChartNoAxesCombined,
    color: 'text-cyan-400',
    active: false,
  },
  {
    title: 'Owners',
    description: 'Manage authorized application owners',
    icon: ShieldCheck,
    color: 'text-emerald-400',
    active: true,
    path: '/owners',
  },
  {
    title: 'Settings',
    description: 'Application preferences and settings',
    icon: Settings,
    color: 'text-pink-400',
    active: false,
  },
]

function Dashboard() {
  const { owner, logout } = useAuth()
  const navigate = useNavigate()

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const handleModuleClick = (module) => {
    if (module.active && module.path) {
      navigate(module.path)
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* Mobile Header */}
      <header className="lg:hidden flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <h1 className="text-xl font-bold tracking-wide">
          Annai<span className="text-emerald-400">Finance</span>
        </h1>

        <button
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          className="rounded-lg bg-slate-800 p-2"
          aria-label="Toggle navigation"
        >
          {mobileMenuOpen ? <X size={22} /> : <Menu size={22} />}
        </button>
      </header>

      <div className="flex min-h-screen">

        {/* Desktop Sidebar */}
        <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-slate-800 bg-slate-900/60 p-6">

          <div className="mb-12">
            <h1 className="text-2xl font-bold">
              Annai<span className="text-emerald-400">Finance</span>
            </h1>
            <p className="text-xs text-slate-500 mt-1">
              Financial Management System
            </p>
          </div>

          <p className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-4">
            Workspace
          </p>

          <nav className="space-y-2 flex-1">
            {modules.map((module) => {
              const Icon = module.icon

              return (
                <button
                  key={module.title}
                  onClick={() => handleModuleClick(module)}
                  disabled={!module.active}
                  className={`w-full flex items-center gap-3 rounded-xl px-4 py-3 text-left transition ${
                    module.active
                      ? 'bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20'
                      : 'text-slate-500 cursor-not-allowed'
                  }`}
                >
                  <Icon size={19} />
                  <span className="text-sm font-medium">
                    {module.title}
                  </span>
                </button>
              )
            })}
          </nav>

          <div className="border-t border-slate-800 pt-5">
            <div className="mb-4">
              <p className="text-sm font-semibold text-white">
                {owner?.full_name}
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Authorized Owner
              </p>
            </div>

            <button
              onClick={handleLogout}
              className="flex items-center gap-3 text-sm text-red-400 hover:text-red-300 transition"
            >
              <LogOut size={18} />
              Logout
            </button>
          </div>
        </aside>

        {/* Main Content */}
        <main className="flex-1 min-w-0 p-5 sm:p-8 lg:p-10">

          {/* Mobile Dropdown */}
          {mobileMenuOpen && (
            <div className="lg:hidden mb-6 rounded-xl border border-slate-800 bg-slate-900 p-4">

              <p className="text-sm font-semibold text-white mb-1">
                {owner?.full_name}
              </p>

              <p className="text-xs text-slate-500 mb-4">
                Authorized Owner
              </p>

              <div className="grid grid-cols-2 gap-2">
                {modules.map((module) => {
                  const Icon = module.icon

                  return (
                    <button
                      key={module.title}
                      disabled={!module.active}
                      onClick={() => {
                        handleModuleClick(module)
                        setMobileMenuOpen(false)
                      }}
                      className={`flex items-center gap-2 rounded-lg p-3 text-sm ${
                        module.active
                          ? 'bg-emerald-500/10 text-emerald-400'
                          : 'bg-slate-800/50 text-slate-500'
                      }`}
                    >
                      <Icon size={17} />
                      {module.title}
                    </button>
                  )
                })}
              </div>

              <button
                onClick={handleLogout}
                className="mt-5 flex items-center gap-2 text-sm text-red-400"
              >
                <LogOut size={17} />
                Logout
              </button>
            </div>
          )}

          {/* Page Heading */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-10">

            <div>
              <p className="text-sm text-emerald-400 font-medium mb-2">
                WORKSPACE
              </p>

              <h2 className="text-3xl font-bold tracking-tight">
                Welcome back, {owner?.full_name?.split(' ')[0]}
              </h2>

              <p className="text-slate-400 mt-2">
                Manage your business operations from one place.
              </p>
            </div>

            <div className="hidden sm:flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-900 px-4 py-3">
              <div className="rounded-lg bg-emerald-500/10 p-2">
                <ShieldCheck className="text-emerald-400" size={20} />
              </div>

              <div>
                <p className="text-xs text-slate-500">Signed in as</p>
                <p className="text-sm font-semibold">
                  {owner?.username}
                </p>
              </div>
            </div>

          </div>

          {/* Section Heading */}
          <div className="flex items-center justify-between mb-5">
            <div>
              <h3 className="text-lg font-semibold">
                Application Modules
              </h3>
              <p className="text-sm text-slate-500 mt-1">
                Select a module to get started.
              </p>
            </div>

            <span className="text-xs text-slate-500 bg-slate-900 border border-slate-800 rounded-lg px-3 py-2">
              9 Modules
            </span>
          </div>

          {/* Module Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">

            {modules.map((module, index) => {
              const Icon = module.icon

              return (
                <button
                  key={module.title}
                  onClick={() => handleModuleClick(module)}
                  disabled={!module.active}
                  className={`group relative min-h-48 rounded-2xl border p-6 text-left transition duration-200 ${
                    module.active
                      ? 'border-emerald-500/30 bg-slate-900 hover:border-emerald-400 hover:bg-slate-800 hover:-translate-y-1 hover:shadow-lg hover:shadow-emerald-500/5 cursor-pointer'
                      : 'border-slate-800 bg-slate-900/60 cursor-not-allowed opacity-75'
                  }`}
                >

                  <div className="flex items-start justify-between mb-7">

                    <div className={`rounded-xl bg-slate-800 p-3 ${module.color}`}>
                      <Icon size={25} />
                    </div>

                    {module.active ? (
                      <span className="text-xs font-semibold text-emerald-400 bg-emerald-500/10 px-3 py-1.5 rounded-full">
                        Active
                      </span>
                    ) : (
                      <LockKeyhole size={16} className="text-slate-600" />
                    )}

                  </div>

                  <h4 className={`text-lg font-semibold mb-2 ${
                    module.active
                      ? 'text-white group-hover:text-emerald-400'
                      : 'text-slate-300'
                  }`}>
                    {module.title}
                  </h4>

                  <p className="text-sm text-slate-500 leading-relaxed">
                    {module.description}
                  </p>

                  {!module.active && (
                    <span className="absolute bottom-5 right-5 text-[10px] uppercase tracking-wider text-slate-600">
                      Coming soon
                    </span>
                  )}

                  <span className="sr-only">
                    Module {index + 1}
                  </span>

                </button>
              )
            })}

          </div>

          {/* Footer */}
          <div className="mt-12 border-t border-slate-800 pt-6 flex flex-col sm:flex-row justify-between gap-2">
            <p className="text-xs text-slate-600">
              AnnaiFinance 2.0
            </p>

            <p className="text-xs text-slate-600">
              Authorized personnel only.
            </p>
          </div>

        </main>
      </div>
    </div>
  )
}

export default Dashboard