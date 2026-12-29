import { Plus, RefreshCw, ChevronRight } from 'lucide-react'
import { formatDate } from '../../utils/reports'

const FILTER_OPTIONS = [
  { value: '', label: 'All' },
  { value: 'DRAFT', label: 'Draft' },
  { value: 'ACTIVE', label: 'Active' },
  { value: 'COMPLETED', label: 'Completed' },
]

export function ChitStatusBadge({ status }) {
  const normalized = String(status || '').toUpperCase()
  const styles =
    normalized === 'ACTIVE'
      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
      : normalized === 'DRAFT'
        ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
        : normalized === 'COMPLETED'
          ? 'border-sky-500/30 bg-sky-500/10 text-sky-300'
          : normalized === 'SCHEDULED'
            ? 'border-slate-600 bg-slate-800 text-slate-300'
            : 'border-slate-700 bg-slate-800 text-slate-300'

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${styles}`}
    >
      {normalized || '—'}
    </span>
  )
}

export default function ChitGroupsOverview({
  groups,
  statusFilter,
  onStatusFilterChange,
  loading,
  onRefresh,
  onCreateGroup,
  onSelectGroup,
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-2">
          {FILTER_OPTIONS.map((opt) => {
            const active = statusFilter === opt.value
            return (
              <button
                key={opt.value || 'ALL'}
                type="button"
                onClick={() => onStatusFilterChange(opt.value)}
                className={`rounded-xl px-3.5 py-1.5 text-sm font-medium transition ${
                  active
                    ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                    : 'text-slate-400 hover:bg-slate-800/70 hover:text-white'
                }`}
              >
                {opt.label}
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
          >
            <RefreshCw size={15} />
            Refresh
          </button>

          <button
            type="button"
            onClick={onCreateGroup}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
          >
            <Plus size={16} />
            Create Group
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Group Code</th>
              <th className="px-4 py-3">Group Name</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">First Auction Date</th>
              <th className="px-4 py-3 text-center">Duration</th>
              <th className="px-4 py-3 text-center">Tracked Participants</th>
              <th className="px-4 py-3 text-right">Open</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                  Loading chit groups...
                </td>
              </tr>
            ) : !groups.length ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center">
                  <p className="font-medium text-white">No chit groups found</p>
                  <p className="mt-1 text-xs text-slate-400">
                    {statusFilter
                      ? 'Try switching the status filter or create a new chit group.'
                      : 'Click Create Group to set up your first chit group.'}
                  </p>
                </td>
              </tr>
            ) : (
              groups.map((group) => (
                <tr
                  key={group.id}
                  onClick={() => onSelectGroup(group.id)}
                  className="cursor-pointer transition hover:bg-slate-800/40"
                >
                  <td className="px-4 py-3 font-semibold text-emerald-300">
                    #{group.group_code}
                  </td>
                  <td className="px-4 py-3 font-medium text-white">
                    {group.group_name}
                  </td>
                  <td className="px-4 py-3">
                    <ChitStatusBadge status={group.status} />
                  </td>
                  <td className="px-4 py-3 text-slate-300">
                    {formatDate(group.first_auction_date)}
                  </td>
                  <td className="px-4 py-3 text-center text-slate-300">
                    {group.duration_months} mo
                  </td>
                  <td className="px-4 py-3 text-center font-medium text-white">
                    {group.participant_count ?? 0}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onSelectGroup(group.id)
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-emerald-500/40 hover:text-emerald-300"
                    >
                      Open
                      <ChevronRight size={14} />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
