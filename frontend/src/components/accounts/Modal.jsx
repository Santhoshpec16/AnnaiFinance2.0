import { X } from 'lucide-react'

const ACCOUNT_STATUS_STYLES = {
  ACTIVE: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  CLOSED: 'border-slate-600 bg-slate-800 text-slate-300',
}

const PROGRESS_STATUS_STYLES = {
  AHEAD: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  ON_TRACK: 'border-sky-500/30 bg-sky-500/10 text-sky-400',
  BEHIND: 'border-rose-500/30 bg-rose-500/10 text-rose-400',
}

const CLOSURE_TYPE_STYLES = {
  RENEWED: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300',
  COMPLETELY_CLOSED: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
}

export function StatusBadge({ status, variant = 'account' }) {
  const normalized = String(status || 'UNKNOWN').toUpperCase()

  const stylesMap =
    variant === 'progress'
      ? PROGRESS_STATUS_STYLES
      : variant === 'closure'
        ? CLOSURE_TYPE_STYLES
        : ACCOUNT_STATUS_STYLES

  const label =
    normalized === 'ON_TRACK'
      ? 'ON TRACK'
      : normalized === 'COMPLETELY_CLOSED'
        ? 'COMPLETELY CLOSED'
        : normalized

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        stylesMap[normalized] ||
        'border-slate-700 bg-slate-800 text-slate-300'
      }`}
    >
      {label}
    </span>
  )
}

export function Modal({ title, subtitle, onClose, children, size = 'max-w-lg' }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <div
        className={`my-auto flex max-h-[92vh] w-full flex-col ${size} rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl`}
      >
        <div className="flex shrink-0 items-start justify-between border-b border-slate-800 px-6 py-5">
          <div>
            <h2 className="text-lg font-semibold text-white">{title}</h2>
            {subtitle && (
              <p className="mt-1 text-sm text-slate-400">{subtitle}</p>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            aria-label="Close modal"
          >
            <X size={19} />
          </button>
        </div>

        <div className="overflow-y-auto p-6">{children}</div>
      </div>
    </div>
  )
}

export function FormField({ label, required, children, hint, error }) {
  return (
    <div>
      <label className="mb-2 block text-sm font-medium text-slate-300">
        {label}
        {required && <span className="ml-1 text-rose-400">*</span>}
      </label>

      {children}

      {error ? (
        <p className="mt-1.5 text-xs text-rose-400">{error}</p>
      ) : (
        hint && <p className="mt-1.5 text-xs text-slate-500">{hint}</p>
      )}
    </div>
  )
}
