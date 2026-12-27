import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, Search } from 'lucide-react'
import { getClosureLeaderboard } from '../../api/reports'
import AppLayout from '../../components/layout/AppLayout'
import {
  ClosureBandBadge,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../components/common/ReportUi'
import { formatDate, formatINR, getErrorMessage } from '../../utils/reports'

const BAND_FILTERS = [
  { key: 'ALL', label: 'All' },
  { key: 'READY_FOR_CLOSURE', label: 'Ready for Closure' },
  { key: 'RED', label: '0–5 days' },
  { key: 'YELLOW', label: '6–10 days' },
  { key: 'GREEN', label: '11–15 days' },
  { key: 'GREY', label: '16+ days' },
]

export default function ClosureLeaderboardReport() {
  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [band, setBand] = useState('ALL')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  const loadReport = useCallback(async (query, selectedBand) => {
    setLoading(true)
    setError('')
    try {
      const response = await getClosureLeaderboard({
        search: query,
        band: selectedBand,
      })
      setData(response)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getClosureLeaderboard({ search: debouncedSearch, band })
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
  }, [debouncedSearch, band])

  const items = data?.items || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Accounts Leading to Closure"
          description="Active accounts ranked by remaining collection days. Ready-for-closure accounts remain visible until officially closed."
          actions={
            <button
              type="button"
              onClick={() => loadReport(debouncedSearch, band)}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
              Refresh
            </button>
          }
        />

        {/* Filters */}
        <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-4">
          <div className="relative w-full sm:max-w-sm">
            <Search
              size={16}
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
            />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search customer, mobile, or account #..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-slate-500 outline-none focus:border-emerald-500"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {BAND_FILTERS.map((filter) => (
              <button
                key={filter.key}
                type="button"
                onClick={() => setBand(filter.key)}
                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  band === filter.key
                    ? 'border-emerald-500 bg-emerald-500/15 text-emerald-300'
                    : 'border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600 hover:text-slate-200'
                }`}
              >
                {filter.label}
              </button>
            ))}
          </div>
        </div>

        {loading && !data ? (
          <LoadingState message="Loading closure leaderboard..." />
        ) : error && !data ? (
          <ErrorState
            message={error}
            onRetry={() => loadReport(debouncedSearch, band)}
          />
        ) : (
          <>
            {error && (
              <ErrorState
                message={error}
                onRetry={() => loadReport(debouncedSearch, band)}
              />
            )}

            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
              <span>
                Showing <strong className="text-white">{data?.total_accounts ?? 0}</strong>{' '}
                accounts
              </span>
              <span>
                Ready for Closure:{' '}
                <strong className="text-emerald-400">
                  {data?.ready_for_closure_count ?? 0}
                </strong>
              </span>
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No accounts approaching closure"
                description="Try clearing the search or selecting another band filter."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[920px] text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-3.5">Customer</th>
                        <th className="px-4 py-3.5">Account</th>
                        <th className="px-4 py-3.5 text-right">Principal</th>
                        <th className="px-4 py-3.5 text-right">Collected</th>
                        <th className="px-4 py-3.5 text-right">Outstanding</th>
                        <th className="px-4 py-3.5 text-right">Daily Collection</th>
                        <th className="px-4 py-3.5">Start Date</th>
                        <th className="px-4 py-3.5 text-right">Days Remaining</th>
                        <th className="px-4 py-3.5 text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {items.map((item) => (
                        <tr
                          key={item.account_id}
                          className={`hover:bg-slate-800/30 ${
                            item.ready_for_closure ? 'bg-emerald-500/5' : ''
                          }`}
                        >
                          <td className="px-4 py-3.5 font-medium text-white">
                            {item.customer_name}
                          </td>
                          <td className="px-4 py-3.5 text-slate-300">
                            #{item.account_number}
                          </td>
                          <td className="px-4 py-3.5 text-right text-slate-200">
                            {formatINR(item.original_principal)}
                          </td>
                          <td className="px-4 py-3.5 text-right text-emerald-300">
                            {formatINR(item.total_collected)}
                          </td>
                          <td className="px-4 py-3.5 text-right font-semibold text-amber-300">
                            {formatINR(item.outstanding_balance)}
                          </td>
                          <td className="px-4 py-3.5 text-right text-slate-200">
                            {formatINR(item.daily_collection_amount)}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3.5 text-slate-400">
                            {formatDate(item.disbursement_date)}
                          </td>
                          <td className="px-4 py-3.5 text-right font-semibold text-white">
                            {item.remaining_financial_days}
                          </td>
                          <td className="px-4 py-3.5 text-right">
                            <ClosureBandBadge indicator={item.closure_indicator} />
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
