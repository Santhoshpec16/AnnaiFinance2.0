import { useMemo } from 'react'
import {
  AlertCircle,
  CalendarDays,
  ChevronRight,
  Phone,
  RefreshCw,
  Search,
  Users,
  X,
} from 'lucide-react'

import { formatLongDate } from '../../utils/collections'

const DAILY_STATUS_FILTERS = [
  { key: 'ALL', label: 'All' },
  { key: 'COLLECTED', label: 'Collected' },
  { key: 'LEAVE', label: 'Leave' },
  { key: 'UNMARKED', label: 'Unmarked' },
]

function StatusSummary({ customer }) {
  const collected = Number(customer.collected_accounts || 0)
  const leave = Number(customer.leave_accounts || 0)
  const total = Number(customer.total_accounts || 0)
  const unmarked = Math.max(0, total - collected - leave)

  const parts = []
  if (collected > 0) {
    parts.push({
      key: 'collected',
      text: `${collected} Collected`,
      className: 'text-emerald-400',
    })
  }
  if (leave > 0) {
    parts.push({
      key: 'leave',
      text: `${leave} Leave`,
      className: 'text-amber-400',
    })
  }
  if (unmarked > 0) {
    parts.push({
      key: 'unmarked',
      text: `${unmarked} Unmarked`,
      className: 'text-slate-300',
    })
  }

  if (parts.length === 0) {
    return <span className="text-xs text-slate-500">No active accounts</span>
  }

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-medium">
      {parts.map((part, index) => (
        <span key={part.key} className="inline-flex items-center gap-2">
          {index > 0 && <span className="text-slate-600">·</span>}
          <span className={part.className}>{part.text}</span>
        </span>
      ))}
    </div>
  )
}

export default function DailyCustomerList({
  collectionDate,
  todayDate,
  dateError,
  onDateChange,
  statusFilter,
  onStatusFilterChange,
  searchQuery,
  onSearchChange,
  customers,
  loading,
  refreshing,
  error,
  onRefresh,
  onSelectCustomer,
}) {
  const isBackdated = !dateError && collectionDate < todayDate

  const filteredAndSortedCustomers = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()

    const list = customers.filter((customer) => {
      if (!query) return true
      const nameMatch = String(customer.customer_name || '')
        .toLowerCase()
        .includes(query)
      const mobileMatch = String(customer.mobile_number || '')
        .toLowerCase()
        .includes(query)
      return nameMatch || mobileMatch
    })

    return [...list].sort((a, b) =>
      String(a.customer_name || '').localeCompare(
        String(b.customer_name || ''),
        'en',
        { sensitivity: 'base' },
      ),
    )
  }, [customers, searchQuery])

  const activeFilterLabel =
    DAILY_STATUS_FILTERS.find((item) => item.key === statusFilter)?.label ||
    'All'

  const showUnmarkedEmptyState =
    !loading &&
    !error &&
    !dateError &&
    !searchQuery.trim() &&
    statusFilter === 'UNMARKED' &&
    filteredAndSortedCustomers.length === 0

  return (
    <div className="space-y-4">
      {/* Date, Search and Filter Controls */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          {/* Customer Name / Mobile Search */}
          <div className="relative flex-1 max-w-md">
            <Search
              size={16}
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Search by customer name or mobile..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950/70 pl-10 pr-9 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-500 hover:bg-slate-800 hover:text-white"
                aria-label="Clear search"
              >
                <X size={14} />
              </button>
            )}
          </div>

          {/* Collection Date + Refresh */}
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm">
              <CalendarDays size={16} className="shrink-0 text-emerald-400" />
              <span className="text-xs font-medium text-slate-400">Date</span>
              <input
                type="date"
                max={todayDate}
                value={collectionDate}
                onChange={(event) => onDateChange(event.target.value)}
                className="bg-transparent text-sm font-medium text-white focus:outline-none scheme-dark"
                aria-label="Collection date"
              />
            </label>

            <button
              type="button"
              onClick={onRefresh}
              disabled={loading || refreshing || Boolean(dateError)}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800/70 px-3.5 py-2.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
            >
              <RefreshCw
                size={14}
                className={refreshing ? 'animate-spin' : ''}
              />
              Refresh
            </button>
          </div>
        </div>

        {/* Status filter pills */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
          <div className="flex flex-wrap items-center gap-2">
            {DAILY_STATUS_FILTERS.map((filter) => {
              const active = statusFilter === filter.key
              return (
                <button
                  key={filter.key}
                  type="button"
                  onClick={() => onStatusFilterChange(filter.key)}
                  className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? 'bg-emerald-500 text-slate-950'
                      : 'border border-slate-700 bg-slate-950/50 text-slate-300 hover:bg-slate-800 hover:text-white'
                  }`}
                >
                  {filter.label}
                </button>
              )
            })}
          </div>

          {!loading && !error && !dateError && (
            <p className="text-xs text-slate-400">
              {filteredAndSortedCustomers.length} customer
              {filteredAndSortedCustomers.length === 1 ? '' : 's'}
            </p>
          )}
        </div>

        {/* Date banners */}
        {dateError && (
          <div className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs font-medium text-rose-300">
            <AlertCircle size={15} className="shrink-0" />
            <span>{dateError}</span>
          </div>
        )}

        {isBackdated && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-500/25 bg-amber-500/10 px-3.5 py-2 text-xs text-amber-200">
            <CalendarDays size={14} className="shrink-0 text-amber-400" />
            <span>
              Recording collection for {formatLongDate(collectionDate)}.
            </span>
          </div>
        )}
      </div>

      {/* API Error Banner */}
      {error && !dateError && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/25 bg-rose-500/10 p-4">
          <div className="flex items-center gap-2 text-sm text-rose-300">
            <AlertCircle size={18} className="shrink-0" />
            <span>{error}</span>
          </div>

          <button
            type="button"
            onClick={onRefresh}
            className="shrink-0 rounded-lg border border-rose-500/30 px-3 py-1.5 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/20"
          >
            Retry
          </button>
        </div>
      )}

      {/* Loading state */}
      {loading && !dateError && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center">
          <RefreshCw
            size={24}
            className="mx-auto animate-spin text-emerald-400"
          />
          <p className="mt-3 text-sm text-slate-400">
            Loading customers for {formatLongDate(collectionDate)}...
          </p>
        </div>
      )}

      {/* Empty states */}
      {!loading &&
        !error &&
        !dateError &&
        filteredAndSortedCustomers.length === 0 && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-800 text-slate-400">
              <Users size={22} />
            </div>

            {showUnmarkedEmptyState ? (
              <>
                <p className="mt-4 text-sm font-medium text-white">
                  All caught up! There are no customers with unmarked accounts
                  for this date.
                </p>
                <button
                  type="button"
                  onClick={() => onStatusFilterChange('ALL')}
                  className="mt-4 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  View All
                </button>
              </>
            ) : searchQuery.trim() ? (
              <>
                <p className="mt-4 text-sm font-medium text-white">
                  No customers match &ldquo;{searchQuery.trim()}&rdquo;.
                </p>
                <button
                  type="button"
                  onClick={() => onSearchChange('')}
                  className="mt-4 rounded-xl border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800"
                >
                  Clear search
                </button>
              </>
            ) : statusFilter !== 'ALL' ? (
              <>
                <p className="mt-4 text-sm font-medium text-white">
                  No customers with {activeFilterLabel.toLowerCase()} accounts
                  for {formatLongDate(collectionDate)}.
                </p>
                <button
                  type="button"
                  onClick={() => onStatusFilterChange('ALL')}
                  className="mt-4 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  View All
                </button>
              </>
            ) : (
              <p className="mt-4 text-sm text-slate-400">
                No eligible active customer accounts found for{' '}
                {formatLongDate(collectionDate)}.
              </p>
            )}
          </div>
        )}

      {/* Customer List (Desktop table + Mobile compact cards) */}
      {!loading &&
        !error &&
        !dateError &&
        filteredAndSortedCustomers.length > 0 && (
          <>
            {/* Desktop table */}
            <div className="hidden md:block overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 bg-slate-900/90 text-xs uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-5 py-3.5 font-semibold">Customer</th>
                    <th className="px-5 py-3.5 font-semibold">Mobile</th>
                    <th className="px-5 py-3.5 font-semibold">Accounts</th>
                    <th className="px-5 py-3.5 font-semibold">
                      Collection Status
                    </th>
                    <th className="px-5 py-3.5 text-right font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {filteredAndSortedCustomers.map((customer) => (
                    <tr
                      key={customer.customer_id}
                      onClick={() => onSelectCustomer(customer)}
                      className="cursor-pointer transition hover:bg-slate-800/45"
                    >
                      <td className="px-5 py-3.5 font-semibold text-white">
                        {customer.customer_name}
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        <span className="inline-flex items-center gap-1.5">
                          <Phone size={13} className="text-slate-500" />
                          {customer.mobile_number || '—'}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        {customer.total_accounts} Account
                        {customer.total_accounts === 1 ? '' : 's'}
                      </td>
                      <td className="px-5 py-3.5">
                        <StatusSummary customer={customer} />
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <button
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation()
                            onSelectCustomer(customer)
                          }}
                          className="inline-flex items-center gap-1 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-400 transition hover:bg-emerald-500 hover:text-slate-950"
                        >
                          Open
                          <ChevronRight size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </div>

            {/* Mobile compact customer rows */}
            <div className="md:hidden space-y-2.5">
              {filteredAndSortedCustomers.map((customer) => (
                <button
                  key={customer.customer_id}
                  type="button"
                  onClick={() => onSelectCustomer(customer)}
                  className="w-full rounded-2xl border border-slate-800 bg-slate-900 p-4 text-left transition active:bg-slate-800/70"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-base font-semibold text-white">
                        {customer.customer_name}
                      </p>
                      <p className="mt-0.5 inline-flex items-center gap-1.5 text-xs text-slate-400">
                        <Phone size={12} />
                        {customer.mobile_number || '—'}
                        <span className="text-slate-600">·</span>
                        <span>
                          {customer.total_accounts} Account
                          {customer.total_accounts === 1 ? '' : 's'}
                        </span>
                      </p>
                    </div>

                    <span className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-400">
                      Open
                      <ChevronRight size={14} />
                    </span>
                  </div>

                  <div className="mt-3 border-t border-slate-800/80 pt-2.5">
                    <StatusSummary customer={customer} />
                  </div>
                </button>
              ))}
            </div>
          </>
        )}
    </div>
  )
}
