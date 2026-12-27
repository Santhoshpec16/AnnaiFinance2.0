import { AlertCircle, Inbox, LoaderCircle, RefreshCw } from 'lucide-react'
import { CLOSURE_BAND_CONFIG } from '../../utils/reports'

export function MetricCard({
  label,
  value,
  hint,
  icon: Icon,
  valueClassName = 'text-white',
  iconClassName = 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
}) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
            {label}
          </p>
          <p className={`mt-2 truncate text-2xl font-semibold ${valueClassName}`}>
            {value}
          </p>
          {hint && <p className="mt-1.5 text-xs text-slate-500">{hint}</p>}
        </div>
        {Icon && (
          <div className={`shrink-0 rounded-xl border p-2.5 ${iconClassName}`}>
            <Icon size={18} />
          </div>
        )}
      </div>
    </div>
  )
}

export function ClosureBandBadge({ indicator }) {
  const key = String(indicator || 'GREY').toUpperCase()
  const config = CLOSURE_BAND_CONFIG[key] || CLOSURE_BAND_CONFIG.GREY
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${config.className}`}
    >
      {config.label}
    </span>
  )
}

export function LoadingState({ message = 'Loading data...' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 py-14 text-slate-400">
      <LoaderCircle size={24} className="animate-spin text-emerald-400" />
      <span className="text-sm">{message}</span>
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center">
      <AlertCircle size={24} className="mx-auto text-rose-400" />
      <p className="mt-2 text-sm font-medium text-rose-200">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-2 rounded-lg border border-rose-500/40 px-4 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/20"
        >
          <RefreshCw size={14} />
          Retry
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, description }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 px-6 py-14 text-center">
      <Inbox size={28} className="mx-auto text-slate-600" />
      <p className="mt-3 text-sm font-medium text-slate-300">{title}</p>
      {description && (
        <p className="mt-1 text-xs text-slate-500">{description}</p>
      )}
    </div>
  )
}

export function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        {eyebrow && (
          <p className="text-xs font-semibold uppercase tracking-widest text-emerald-400">
            {eyebrow}
          </p>
        )}
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-white sm:text-3xl">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 text-sm text-slate-400">{description}</p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2.5">{actions}</div>
      )}
    </div>
  )
}
