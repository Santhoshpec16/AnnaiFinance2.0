import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { getDailyLeaves } from '../../api/reports'
import AppLayout from '../../components/layout/AppLayout'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../components/common/ReportUi'
import { formatDate, getErrorMessage, getTodayDate } from '../../utils/reports'

export default function DailyLeavesReport() {
  const [leaveDate, setLeaveDate] = useState(getTodayDate)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadReport = useCallback(async (selectedDate) => {
    setLoading(true)
    setError('')
    try {
      const response = await getDailyLeaves(selectedDate)
      setData(response)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getDailyLeaves(leaveDate)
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
  }, [leaveDate])

  const items = data?.items || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Daily Customer Leave List"
          description="Full-customer leaves and individual account leaves recorded for the selected date."
          actions={
            <>
              <input
                type="date"
                value={leaveDate}
                max={getTodayDate()}
                onChange={(e) => setLeaveDate(e.target.value || getTodayDate())}
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                aria-label="Leave date"
              />
              <button
                type="button"
                onClick={() => loadReport(leaveDate)}
                disabled={loading}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
                Refresh
              </button>
            </>
          }
        />

        {loading && !data ? (
          <LoadingState message="Loading daily leaves..." />
        ) : error && !data ? (
          <ErrorState message={error} onRetry={() => loadReport(leaveDate)} />
        ) : (
          <>
            {error && (
              <ErrorState message={error} onRetry={() => loadReport(leaveDate)} />
            )}

            <div className="flex flex-wrap gap-4 text-xs text-slate-400">
              <span>
                Entries: <strong className="text-white">{data?.total_entries ?? 0}</strong>
              </span>
              <span>
                Total accounts on leave:{' '}
                <strong className="text-amber-300">
                  {data?.total_leave_accounts ?? 0}
                </strong>
              </span>
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No leave records found"
                description="No leaves were recorded for this date."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-5 py-3.5">Customer</th>
                        <th className="px-5 py-3.5">Type</th>
                        <th className="px-5 py-3.5">Account</th>
                        <th className="px-5 py-3.5">Leave Date</th>
                        <th className="px-5 py-3.5">Reason</th>
                        <th className="px-5 py-3.5 text-right">Affected Accounts</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {items.map((item, idx) => {
                        const isFull = item.leave_type === 'FULL_CUSTOMER_LEAVE'
                        return (
                          <tr
                            key={`${item.customer_id}-${item.account_id || 'full'}-${idx}`}
                            className="hover:bg-slate-800/30"
                          >
                            <td className="px-5 py-3.5 font-medium text-white">
                              {item.customer_name}
                            </td>
                            <td className="px-5 py-3.5">
                              <span
                                className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                                  isFull
                                    ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                                    : 'border-slate-700 bg-slate-800 text-slate-300'
                                }`}
                              >
                                {isFull
                                  ? 'Full Customer Leave'
                                  : 'Individual Account Leave'}
                              </span>
                            </td>
                            <td className="px-5 py-3.5 text-slate-300">
                              {isFull ? 'All accounts' : `#${item.account_number}`}
                            </td>
                            <td className="whitespace-nowrap px-5 py-3.5 text-slate-400">
                              {formatDate(item.leave_date)}
                            </td>
                            <td className="px-5 py-3.5 text-slate-300">
                              {item.leave_reason || '—'}
                            </td>
                            <td className="px-5 py-3.5 text-right font-semibold text-white">
                              {item.affected_accounts_count}
                            </td>
                          </tr>
                        )
                      })}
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
