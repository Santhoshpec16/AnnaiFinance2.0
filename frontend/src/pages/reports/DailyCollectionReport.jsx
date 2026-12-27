import { useCallback, useEffect, useState } from 'react'
import { Banknote, Download, RefreshCw, Smartphone, Wallet } from 'lucide-react'
import {
  downloadDailyCollectionExcel,
  getDailyCollection,
} from '../../api/reports'
import AppLayout from '../../components/layout/AppLayout'
import {
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
} from '../../components/common/ReportUi'
import {
  formatINR,
  formatTimeIST,
  getErrorMessage,
  getTodayDate,
} from '../../utils/reports'

export default function DailyCollectionReport() {
  const [collectionDate, setCollectionDate] = useState(getTodayDate)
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
      await downloadDailyCollectionExcel(collectionDate)
    } catch (err) {
      setExportError(getErrorMessage(err))
    } finally {
      setDownloading(false)
    }
  }

  const loadReport = useCallback(async (selectedDate) => {
    setLoading(true)
    setError('')
    try {
      const response = await getDailyCollection(selectedDate)
      setData(response)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getDailyCollection(collectionDate)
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
  }, [collectionDate])

  const items = data?.items || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Daily Collection Report"
          description="Customer-wise final collection events showing Cash, GPay, and total amounts."
          actions={
            <>
              <input
                type="date"
                value={collectionDate}
                max={getTodayDate()}
                onChange={(e) => setCollectionDate(e.target.value || getTodayDate())}
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                aria-label="Collection date"
              />
              <button
                type="button"
                onClick={handleDownloadExcel}
                disabled={downloading}
                className="inline-flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-sm font-semibold text-emerald-300 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Download size={15} className={downloading ? 'animate-pulse' : ''} />
                {downloading ? 'Downloading...' : 'Download Excel'}
              </button>
              <button
                type="button"
                onClick={() => loadReport(collectionDate)}
                disabled={loading}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
                Refresh
              </button>
            </>
          }
        />

        {exportError && (
          <ErrorState message={exportError} onRetry={handleDownloadExcel} />
        )}

        {loading && !data ? (
          <LoadingState message="Loading daily collection report..." />
        ) : error && !data ? (
          <ErrorState message={error} onRetry={() => loadReport(collectionDate)} />
        ) : (
          <>
            {error && (
              <ErrorState message={error} onRetry={() => loadReport(collectionDate)} />
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <MetricCard
                label="Total Cash"
                value={formatINR(data?.total_cash)}
                icon={Banknote}
              />
              <MetricCard
                label="Total GPay"
                value={formatINR(data?.total_gpay)}
                icon={Smartphone}
              />
              <MetricCard
                label="Grand Total"
                value={formatINR(data?.grand_total)}
                hint={`${data?.event_count ?? 0} ${(data?.event_count ?? 0) === 1 ? 'collection event' : 'collection events'}`}
                icon={Wallet}
                valueClassName="text-emerald-400"
              />
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No collections found for this date"
                description="Try selecting a different historical date."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-5 py-3.5">Customer</th>
                        <th className="px-5 py-3.5">Time</th>
                        <th className="px-5 py-3.5 text-right">Cash</th>
                        <th className="px-5 py-3.5 text-right">GPay</th>
                        <th className="px-5 py-3.5 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {items.map((item) => (
                        <tr key={item.event_id} className="hover:bg-slate-800/30">
                          <td className="px-5 py-3.5 font-medium text-white">
                            {item.customer_name}
                          </td>
                          <td className="whitespace-nowrap px-5 py-3.5 text-slate-300">
                            {formatTimeIST(item.recorded_at)}
                          </td>
                          <td className="px-5 py-3.5 text-right text-slate-200">
                            {formatINR(item.cash_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-right text-slate-200">
                            {formatINR(item.gpay_amount)}
                          </td>
                          <td className="px-5 py-3.5 text-right font-semibold text-emerald-300">
                            {formatINR(item.total_amount)}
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
