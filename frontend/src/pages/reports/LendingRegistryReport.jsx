import { useCallback, useEffect, useState } from 'react'
import { Download, HandCoins, RefreshCw, Search, Wallet } from 'lucide-react'
import {
  downloadLendingRegistryExcel,
  getLendingRegistry,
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
  formatDate,
  formatINR,
  formatReferenceNumber,
  getCurrentMonth,
  getErrorMessage,
} from '../../utils/reports'

export default function LendingRegistryReport() {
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
      await downloadLendingRegistryExcel({ month, search: debouncedSearch })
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
      const response = await getLendingRegistry({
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
    getLendingRegistry({ month, search: debouncedSearch })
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

  const items = data?.items || []

  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Monthly Loan Lending Registry"
          description="Digital loan issuing register showing all disbursements and reference numbers for the selected month."
          actions={
            <>
              <input
                type="month"
                value={month}
                onChange={(e) => setMonth(e.target.value || getCurrentMonth())}
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                aria-label="Registry month"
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
                onClick={() => loadReport(month, debouncedSearch)}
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

        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
          <div className="relative max-w-sm">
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
        </div>

        {loading && !data ? (
          <LoadingState message="Loading lending registry..." />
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

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <MetricCard
                label="Total Principal Issued"
                value={formatINR(data?.total_principal)}
                hint={`${data?.total_loans ?? 0} ${(data?.total_loans ?? 0) === 1 ? 'loan' : 'loans'}`}
                icon={HandCoins}
              />
              <MetricCard
                label="Total Upfront Interest"
                value={formatINR(data?.total_upfront_interest)}
                icon={Wallet}
                valueClassName="text-amber-300"
                iconClassName="text-amber-400 bg-amber-500/10 border-amber-500/20"
              />
              <MetricCard
                label="Total Net Handover"
                value={formatINR(data?.total_net_handover)}
                icon={Wallet}
                valueClassName="text-emerald-400"
              />
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No loans issued in this month"
                description="Try selecting a different month or clearing your search."
              />
            ) : (
              <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[920px] text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-3.5">Date</th>
                        <th className="px-4 py-3.5">Customer</th>
                        <th className="px-4 py-3.5">Account</th>
                        <th className="px-4 py-3.5 text-right">Principal</th>
                        <th className="px-4 py-3.5 text-right">Interest %</th>
                        <th className="px-4 py-3.5 text-right">Upfront Interest</th>
                        <th className="px-4 py-3.5 text-right">Net Handover</th>
                        <th className="px-4 py-3.5 text-right">Duration</th>
                        <th className="px-4 py-3.5 text-right">Reference No.</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {items.map((item, idx) => (
                        <tr
                          key={`${item.account_id}-${item.disbursement_date}-${item.formatted_reference_number || idx}`}
                          className="hover:bg-slate-800/30"
                        >
                          <td className="whitespace-nowrap px-4 py-3.5 text-slate-300">
                            {formatDate(item.disbursement_date)}
                          </td>
                          <td className="px-4 py-3.5 font-medium text-white">
                            {item.customer_name}
                          </td>
                          <td className="px-4 py-3.5 text-slate-300">
                            #{item.account_number}
                          </td>
                          <td className="px-4 py-3.5 text-right font-medium text-white">
                            {formatINR(item.principal_amount)}
                          </td>
                          <td className="px-4 py-3.5 text-right text-slate-300">
                            {item.interest_rate}%
                          </td>
                          <td className="px-4 py-3.5 text-right text-amber-300">
                            {formatINR(item.upfront_interest)}
                          </td>
                          <td className="px-4 py-3.5 text-right font-semibold text-emerald-300">
                            {formatINR(item.net_handover_amount)}
                          </td>
                          <td className="px-4 py-3.5 text-right text-slate-300">
                            {item.duration_days} {item.duration_days === 1 ? 'day' : 'days'}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3.5 text-right font-mono text-xs text-slate-200">
                            {item.formatted_reference_number ||
                              formatReferenceNumber(
                                item.reference_year,
                                item.reference_number,
                              )}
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
