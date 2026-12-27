import { useCallback, useEffect, useState } from 'react'
import { Download, RefreshCw, Search } from 'lucide-react'
import {
  downloadMonthlyAttendanceExcel,
  getMonthlyAttendance,
} from '../../api/reports'
import AppLayout from '../../components/layout/AppLayout'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../components/common/ReportUi'
import {
  formatINR,
  formatINRCompact,
  getCurrentMonth,
  getErrorMessage,
} from '../../utils/reports'

export default function MonthlyAttendanceReport() {
  const [month, setMonth] = useState(getCurrentMonth)
  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState('')
  const [exportError, setExportError] = useState('')

  const handleDownloadExcel = async () => {
    if (downloading) return
    setDownloading(true)
    setExportError('')
    try {
      await downloadMonthlyAttendanceExcel({ month, search: debouncedSearch })
    } catch (err) {
      setExportError(getErrorMessage(err))
    } finally {
      setDownloading(false)
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  const loadReport = useCallback(async (selectedMonth, query) => {
    setLoading(true)
    setError('')
    try {
      const response = await getMonthlyAttendance({
        month: selectedMonth,
        search: query,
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
    getMonthlyAttendance({ month, search: debouncedSearch })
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
  }, [month, debouncedSearch])

  const dayColumns = data?.day_columns || []
  const rows = data?.rows || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Monthly Account Payment Attendance"
          description="Calendar-day register showing daily collections per account. '-' indicates leave; blank means no collection or leave."
          actions={
            <div className="flex flex-nowrap items-center gap-2.5">
              <input
                type="month"
                value={month}
                onChange={(e) => setMonth(e.target.value || getCurrentMonth())}
                className="shrink-0 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                aria-label="Attendance month"
              />
              <button
                type="button"
                onClick={handleDownloadExcel}
                disabled={downloading}
                className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-sm font-semibold text-emerald-300 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Download size={15} className={downloading ? 'animate-pulse' : ''} />
                {downloading ? 'Downloading...' : 'Download Excel'}
              </button>
              <button
                type="button"
                onClick={() => loadReport(month, debouncedSearch)}
                disabled={loading}
                className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
                Refresh
              </button>
            </div>
          }
        />

        {exportError && (
          <ErrorState message={exportError} onRetry={handleDownloadExcel} />
        )}

        <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative w-full sm:max-w-sm">
            <Search
              size={16}
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
            />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search customer or account #..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-slate-500 outline-none focus:border-emerald-500"
            />
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
            <span>
              Accounts: <strong className="text-white">{data?.account_count ?? 0}</strong>
            </span>
            <span>
              Month Total:{' '}
              <strong className="text-emerald-400">
                {formatINR(data?.grand_total)}
              </strong>
            </span>
          </div>
        </div>

        {loading && !data ? (
          <LoadingState message="Loading attendance register..." />
        ) : error && !data ? (
          <ErrorState
            message={error}
            onRetry={() => loadReport(month, debouncedSearch)}
          />
        ) : (
          <>
            {error && (
              <ErrorState
                message={error}
                onRetry={() => loadReport(month, debouncedSearch)}
              />
            )}

            {rows.length === 0 ? (
              <EmptyState
                title="No attendance records found"
                description="No accounts had collections in this month."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/60 px-4 py-2 text-xs text-slate-400">
                  <span>
                    Scroll horizontally to view all days (1–{dayColumns.length}) →
                  </span>
                  <span className="hidden text-slate-500 sm:inline">
                    Amounts in ₹ · &apos;-&apos; = Leave
                  </span>
                </div>
                <div className="max-h-[70vh] overflow-auto">
                  <table className="w-max min-w-full border-collapse text-left text-xs">
                    <thead className="sticky top-0 z-20 bg-slate-950 text-[11px] uppercase text-slate-400">
                      <tr>
                        <th className="sticky left-0 z-30 min-w-[180px] border-b border-r border-slate-800 bg-slate-950 px-4 py-3 font-semibold text-slate-300">
                          Account
                        </th>
                        {dayColumns.map((day) => (
                          <th
                            key={day}
                            className="min-w-[68px] border-b border-r border-slate-800/80 px-2.5 py-3 text-center font-semibold"
                          >
                            {day}
                          </th>
                        ))}
                        <th className="min-w-[100px] border-b border-slate-800 px-3 py-3 text-right font-semibold text-emerald-300">
                          Total
                        </th>
                      </tr>
                    </thead>

                    <tbody className="divide-y divide-slate-800/70">
                      {rows.map((row) => (
                        <tr
                          key={row.account_id}
                          className="group hover:bg-slate-800/40"
                        >
                          <td className="sticky left-0 z-10 border-r border-slate-800 bg-slate-900 px-4 py-3 group-hover:bg-slate-800/90">
                            <p className="font-semibold text-white">
                              {row.customer_name} #{row.account_number}
                            </p>
                            {row.account_status === 'CLOSED' && (
                              <span className="mt-0.5 inline-block rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                                Closed
                              </span>
                            )}
                          </td>

                          {dayColumns.map((day) => {
                            const rawValue =
                              row.daily_values?.[String(day)] ??
                              row.daily_values?.[day] ??
                              null
                            const isLeave = rawValue === '-'
                            const hasAmount = rawValue !== null && !isLeave

                            return (
                              <td
                                key={day}
                                className={`whitespace-nowrap border-r border-slate-800/60 px-2.5 py-3 text-center tabular-nums ${
                                  isLeave
                                    ? 'bg-amber-500/10 font-bold text-amber-400'
                                    : hasAmount
                                      ? 'font-medium text-emerald-300'
                                      : 'text-slate-600'
                                }`}
                              >
                                {isLeave
                                  ? '-'
                                  : hasAmount
                                    ? formatINRCompact(rawValue)
                                    : ''}
                              </td>
                            )
                          })}

                          <td className="whitespace-nowrap px-3 py-3 text-right font-semibold text-white tabular-nums">
                            {formatINR(row.row_total)}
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
