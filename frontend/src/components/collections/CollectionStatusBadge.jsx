const STATUS_CONFIG = {
  COLLECTED: {
    label: 'Collected',
    className:
      'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  },
  LEAVE: {
    label: 'Leave',
    className: 'border-amber-500/30 bg-amber-500/10 text-amber-400',
  },
  UNMARKED: {
    label: 'Unmarked',
    className: 'border-slate-600 bg-slate-800 text-slate-300',
  },
}

export default function CollectionStatusBadge({ status, labelOverride }) {
  const normalized = String(status || 'UNMARKED').toUpperCase()
  const config = STATUS_CONFIG[normalized] || STATUS_CONFIG.UNMARKED

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${config.className}`}
    >
      {labelOverride || config.label}
    </span>
  )
}
