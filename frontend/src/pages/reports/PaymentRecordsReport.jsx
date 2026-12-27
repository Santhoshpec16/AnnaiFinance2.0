import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, Search, Wallet } from 'lucide-react'
import { getPaymentRecords } from '../../api/reports'
import AppLayout from '../../components/layout/AppLayout'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
} from '../../components/common/ReportUi'
import {
  formatDate,
  formatINR,
  getErrorMessage,
  getTodayDate,
} from '../../utils/reports'

const PERIOD_OPTIONS = [
  { key: 'CURRENT_WEEK', label: 'Current Week' },
  { key: 'PREVIOUS_WEEK', label: 'Previous Week' },
  { key: 'CURRENT_MONTH', label: 'Current Month' },
  { key: 'PREVIOUS_MONTH', label: 'Previous Month' },
  { key: 'CUSTOM', label: 'Custom Range' },
]

export default function PaymentRecordsReport() {
  const [view, setView] = useState('CUSTOMER')
  const [period, setPeriod] = useState('CURRENT_WEEK')
  const [fromDate, setFromDate] = useState(getTodayDate)
  const [toDate, setToDate] = useState(getTodayDate)
  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  const customRangeError =
    period === 'CUSTOM' && fromDate && toDate && fromDate > toDate
      ? 'Start date cannot be later than end date.'
      : ''

  const loadReport = useCallback(async () => {
    if (period === 'CUSTOM' && (!fromDate || !toDate || fromDate > toDate)) {
      return
    }
    setLoading(true)
    setError('')
    try {
      const response = await getPaymentRecords({
        view,
        period,
        from_date: fromDate,
        to_date: toDate,
        search: debouncedSearch,
      })
      setData(response)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [view, period, fromDate, toDate, debouncedSearch])

  useEffect(() => {
    if (period === 'CUSTOM' && (!fromDate || !toDate || fromDate > toDate)) {
      return undefined
    }
    let active = true
    getPaymentRecords({
      view,
      period,
      from_date: fromDate,
      to_date: toDate,
      search: debouncedSearch,
    })
      .then((response) => {
        if (!active) return
        setData(response)
        setError('')
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [view, period, fromDate, toDate, debouncedSearch])

  const items = data?.items || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Weekly & Monthly Payment Records"
          description="Daily collection totals by customer or account. Weeks follow Monday to Sunday."
          actions={
            <button
              type="button"
              onClick={loadReport}
              disabled={loading || Boolean(customRangeError)}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
              Refresh
            </button>
          }
        />

        {/* Filters */}
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900 p-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            {/* View Toggle */}
            <div className="inline-flex rounded-xl border border-slate-700 bg-slate-950 p-1">
              {[
                { key: 'CUSTOMER', label: 'Customer-wise' },
                { key: 'ACCOUNT', label: 'Account-wise' },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setView(opt.key)}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    view === opt.key
                      ? 'bg-emerald-500 text-slate-950'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {/* Period Selector */}
            <div className="flex flex-wrap gap-2">
              {PERIOD_OPTIONS.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setPeriod(opt.key)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                    period === opt.key
                      ? 'border-emerald-500 bg-emerald-500/15 text-emerald-300'
                      : 'border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600 hover:text-slate-200'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative w-full sm:max-w-sm">
              <Search
                size={16}
                className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
              />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder={
                  view === 'ACCOUNT'
                    ? 'Search customer or account #...'
                    : 'Search customer...'
                }
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-slate-500 outline-none focus:border-emerald-500"
              />
            </div>

            {period === 'CUSTOM' && (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="date"
                  value={fromDate}
                  max={getTodayDate()}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                  aria-label="From date"
                />
                <span className="text-xs text-slate-500">to</span>
                <input
                  type="date"
                  value={toDate}
                  max={getTodayDate()}
                  onChange={(e) => setToDate(e.target.value)}
                  className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                  aria-label="To date"
                />
              </div>
            )}
          </div>

          {customRangeError && (
            <p className="text-xs text-rose-400">{customRangeError}</p>
          )}
        </div>

        {loading && !data ? (
          <LoadingState message="Loading payment records..." />
        ) : error && !data ? (
          <ErrorState message={error} onRetry={loadReport} />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadReport} />}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <MetricCard
                label="Total Collection (Selected Period)"
                value={formatINR(data?.total_collection)}
                hint={
                  data?.period_start && data?.period_end
                    ? `${formatDate(data.period_start)} – ${formatDate(data.period_end)}`
                    : undefined
                }
                icon={Wallet}
                valueClassName="text-emerald-400"
              />
              <MetricCard
                label="Records"
                value={data?.record_count ?? 0}
                hint={view === 'CUSTOMER' ? 'Customer daily totals' : 'Account daily totals'}
              />
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No payment records found"
                description="Try selecting a different period or clearing your search."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[560px] text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-5 py-3.5">Customer</th>
                        {view === 'ACCOUNT' && (
                          <th className="px-5 py-3.5">Account</th>
                        )}
                        <th className="px-5 py-3.5">Date</th>
                        <th className="px-5 py-3.5 text-right">Total Collection</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {items.map((item, idx) => (
                        <tr
                          key={`${item.customer_id}-${item.account_id || 'cust'}-${item.collection_date}-${idx}`}
                          className="hover:bg-slate-800/30"
                        >
                          <td className="px-5 py-3.5 font-medium text-white">
                            {item.customer_name}
                          </td>
                          {view === 'ACCOUNT' && (
                            <td className="px-5 py-3.5 text-slate-300">
                              #{item.account_number}
                            </td>
                          )}
                          <td className="whitespace-nowrap px-5 py-3.5 text-slate-300">
                            {formatDate(item.collection_date)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-semibold text-emerald-300">
                            {formatINR(item.total_payment)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </AppLayout>
  )
}
