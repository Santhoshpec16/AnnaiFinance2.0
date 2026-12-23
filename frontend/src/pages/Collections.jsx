import { useNavigate } from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  History,
  PenLine,
  Wallet,
} from 'lucide-react'

const COLLECTION_MODULES = [
  {
    key: 'daily',
    title: 'Daily Collection',
    description:
      'Record daily customer payments and manage customer/account leave.',
    icon: Wallet,
    iconBgClass: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    badgeLabel: 'Active',
    badgeClass:
      'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
    cardHoverClass:
      'border-emerald-500/30 hover:border-emerald-400 hover:bg-slate-800/80 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-emerald-500/5',
    path: '/collections/daily',
    actionLabel: 'Open Daily Collection',
  },
  {
    key: 'history',
    title: 'Collection History',
    description:
      'View customer and account payment history, transaction details and correction records.',
    icon: History,
    iconBgClass: 'border-sky-500/20 bg-sky-500/10 text-sky-400',
    badgeLabel: 'Active',
    badgeClass: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
    cardHoverClass:
      'border-slate-800 hover:border-sky-400/50 hover:bg-slate-800/70 hover:-translate-y-0.5',
    path: '/collections/history',
    actionLabel: 'Open Collection History',
  },
  {
    key: 'corrections',
    title: 'Payment Correction',
    description:
      'Review and correct incorrectly recorded collection transactions.',
    icon: PenLine,
    iconBgClass: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    badgeLabel: 'Active',
    badgeClass: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    cardHoverClass:
      'border-slate-800 hover:border-amber-400/50 hover:bg-slate-800/70 hover:-translate-y-0.5',
    path: '/collections/corrections',
    actionLabel: 'Open Payment Correction',
  },
]

export default function Collections() {
  const navigate = useNavigate()

  return (
    <div className="min-h-screen space-y-6 bg-slate-950 p-4 pb-10 text-white sm:p-6 lg:p-8">
      {/* Page Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="inline-flex items-center gap-1.5 text-slate-400 transition hover:text-white"
            >
              <ArrowLeft size={14} />
              Dashboard
            </button>
            <span>/</span>
            <span className="text-emerald-400">Collections</span>
          </div>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Collections
          </h1>

          <p className="mt-1 text-sm text-slate-400">
            Choose a collection workflow to record payments, review history, or
            manage corrections.
          </p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/dashboard')}
          className="inline-flex items-center justify-center gap-2 self-start rounded-xl border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:bg-slate-800 hover:text-white sm:self-center"
        >
          <ArrowLeft size={16} />
          Back to Dashboard
        </button>
      </div>

      {/* Three Collection Module Cards */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
        {COLLECTION_MODULES.map((module) => {
          const Icon = module.icon

          return (
            <button
              key={module.key}
              type="button"
              onClick={() => navigate(module.path)}
              className={`group flex min-h-56 flex-col justify-between rounded-2xl border bg-slate-900 p-6 text-left transition duration-200 cursor-pointer ${module.cardHoverClass}`}
            >
              <div>
                <div className="mb-6 flex items-start justify-between gap-3">
                  <div
                    className={`rounded-xl border p-3 ${module.iconBgClass}`}
                  >
                    <Icon size={24} />
                  </div>

                  <span
                    className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${module.badgeClass}`}
                  >
                    {module.badgeLabel}
                  </span>
                </div>

                <h2 className="text-lg font-semibold text-white transition group-hover:text-emerald-300">
                  {module.title}
                </h2>

                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  {module.description}
                </p>
              </div>

              <div className="mt-6 flex items-center justify-between border-t border-slate-800/80 pt-4 text-xs font-semibold text-slate-300 transition group-hover:text-white">
                <span>{module.actionLabel}</span>
                <ArrowRight
                  size={15}
                  className="transition-transform duration-200 group-hover:translate-x-1"
                />
              </div>
            </button>
          )
        })}
      </div>
    </div>
  )
}
