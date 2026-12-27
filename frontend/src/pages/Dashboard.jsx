import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Banknote,
  CalendarX2,
  CheckCircle2,
  HandCoins,
  Layers,
  RefreshCw,
  Smartphone,
  UserCheck,
  Users,
  Wallet,
} from 'lucide-react'
import { getDashboardSummary } from '../api/dashboard'
import AppLayout from '../components/layout/AppLayout'
import {
  ClosureBandBadge,
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
} from '../components/common/ReportUi'
import {
  formatDateTimeIST,
  formatINR,
  formatPaymentMethod,
  getErrorMessage,
  getTodayDate,
} from '../utils/reports'

export default function Dashboard() {
  const [asOfDate, setAsOfDate] = useState(getTodayDate)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadSummary = useCallback(async (selectedDate) => {
    setLoading(true)
    setError('')
    try {
      const response = await getDashboardSummary(selectedDate)
      setData(response)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getDashboardSummary(asOfDate)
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
  }, [asOfDate])

  const business = data?.business_overview
  const today = data?.todays_overview
  const closurePreview = data?.closure_preview || []
  const recentActivity = data?.recent_activity || []

  return (
    <AppLayout>
      <div className="space-y-8">
        <PageHeader
          eyebrow="Home Dashboard"
          title="Business Overview"
          description="Live snapshot of customers, accounts, today's collections, and upcoming closures."
          actions={
            <>
              <input
                type="date"
                value={asOfDate}
                max={getTodayDate()}
                onChange={(e) => setAsOfDate(e.target.value || getTodayDate())}
                className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none focus:border-emerald-500"
                aria-label="As of date"
              />
              <button
                type="button"
                onClick={() => loadSummary(asOfDate)}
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
          <LoadingState message="Loading dashboard summary..." />
        ) : error && !data ? (
          <ErrorState message={error} onRetry={() => loadSummary(asOfDate)} />
        ) : (
          <>
            {error && (
              <ErrorState message={error} onRetry={() => loadSummary(asOfDate)} />
            )}

            {/* A. Business Overview */}
            <section className="space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                Business Overview
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                <MetricCard
                  label="Total Customers"
                  value={business?.total_customers ?? 0}
                  hint="Registered customers"
                  icon={Users}
                />
                <MetricCard
                  label="Active Customers"
                  value={business?.active_customers ?? 0}
                  hint="With at least one active account"
                  icon={UserCheck}
                />
                <MetricCard
                  label="Total Accounts"
                  value={business?.total_accounts ?? 0}
                  hint="Active and closed accounts"
                  icon={Layers}
                />
                <MetricCard
                  label="Active Accounts"
                  value={business?.active_accounts ?? 0}
                  hint="Currently running"
                  icon={Layers}
                  valueClassName="text-emerald-300"
                />
                <MetricCard
                  label="Closed Accounts"
                  value={business?.closed_accounts ?? 0}
                  hint="Permanently closed"
                  icon={CheckCircle2}
                  iconClassName="text-slate-400 bg-slate-800 border-slate-700"
                />
                <MetricCard
                  label="Total Outstanding"
                  value={formatINR(business?.total_outstanding)}
                  hint="Across active accounts"
                  icon={Wallet}
                  valueClassName="text-amber-300"
                  iconClassName="text-amber-400 bg-amber-500/10 border-amber-500/20"
                />
              </div>
            </section>

            {/* B. Today's Overview */}
            <section className="space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                Today&apos;s Overview ({data?.as_of_date || asOfDate})
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                <MetricCard
                  label="Today's Collection"
                  value={formatINR(today?.today_collection)}
                  hint="Total collected"
                  icon={Wallet}
                  valueClassName="text-emerald-400"
                />
                <MetricCard
                  label="Today's Cash Collection"
                  value={formatINR(today?.today_cash_collection)}
                  hint="Cash received"
                  icon={Banknote}
                />
                <MetricCard
                  label="Today's GPay Collection"
                  value={formatINR(today?.today_gpay_collection)}
                  hint="GPay received"
                  icon={Smartphone}
                />
                <MetricCard
                  label="Today's Loans Issued"
                  value={formatINR(today?.today_loans_issued)}
                  hint="Principal disbursed"
                  icon={HandCoins}
                  iconClassName="text-indigo-400 bg-indigo-500/10 border-indigo-500/20"
                />
                <MetricCard
                  label="Today's Leaves"
                  value={today?.today_leaves ?? 0}
                  hint="Accounts marked leave"
                  icon={CalendarX2}
                  iconClassName="text-amber-400 bg-amber-500/10 border-amber-500/20"
                />
                <MetricCard
                  label="Ready for Closure"
                  value={today?.ready_for_closure ?? 0}
                  hint="Active accounts with ₹0 balance"
                  icon={CheckCircle2}
                  valueClassName="text-emerald-300"
                />
              </div>
            </section>

            {/* C & D. Preview Tables */}
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              {/* C. Accounts Approaching Closure */}
              <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-white">
                      Accounts Approaching Closure
                    </h2>
                    <p className="text-xs text-slate-400">
                      Top 5 most urgent active accounts
                    </p>
                  </div>
                  <Link
                    to="/reports/closure-leaderboard"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20"
                  >
                    View all
                    <ArrowRight size={13} />
                  </Link>
                </div>

                {closurePreview.length === 0 ? (
                  <EmptyState
                    title="No accounts approaching closure"
                    description="Active accounts will appear here automatically."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[460px] text-left text-sm">
                      <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
                        <tr>
                          <th className="py-2.5 pr-3">Customer</th>
                          <th className="px-3 py-2.5">Account</th>
                          <th className="px-3 py-2.5 text-right">Outstanding</th>
                          <th className="px-3 py-2.5 text-right">Days</th>
                          <th className="py-2.5 pl-3 text-right">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {closurePreview.map((item) => (
                          <tr key={item.account_id} className="hover:bg-slate-800/30">
                            <td className="py-3 pr-3 font-medium text-white">
                              {item.customer_name}
                            </td>
                            <td className="px-3 py-3 text-slate-300">
                              #{item.account_number}
                            </td>
                            <td className="px-3 py-3 text-right font-medium text-amber-300">
                              {formatINR(item.outstanding_balance)}
                            </td>
                            <td className="px-3 py-3 text-right text-slate-300">
                              {item.remaining_financial_days}
                            </td>
                            <td className="py-3 pl-3 text-right">
                              <ClosureBandBadge indicator={item.closure_indicator} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              {/* D. Recent Collection Activity */}
              <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-white">
                      Recent Collection Activity
                    </h2>
                    <p className="text-xs text-slate-400">
                      Latest 10 collections
                    </p>
                  </div>
                  <Link
                    to="/reports/daily-collection"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700"
                  >
                    Daily Report
                    <ArrowRight size={13} />
                  </Link>
                </div>

                {recentActivity.length === 0 ? (
                  <EmptyState
                    title="No collection activity yet"
                    description="Recorded payments will appear here."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[460px] text-left text-sm">
                      <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
                        <tr>
                          <th className="py-2.5 pr-3">Customer</th>
                          <th className="px-3 py-2.5">Account</th>
                          <th className="px-3 py-2.5 text-right">Amount</th>
                          <th className="px-3 py-2.5">Method</th>
                          <th className="py-2.5 pl-3 text-right">Recorded</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {recentActivity.map((item) => (
                          <tr
                            key={item.transaction_id}
                            className="hover:bg-slate-800/30"
                          >
                            <td className="py-3 pr-3 font-medium text-white">
                              {item.customer_name}
                            </td>
                            <td className="px-3 py-3 text-slate-300">
                              #{item.account_number}
                            </td>
                            <td className="px-3 py-3 text-right font-semibold text-emerald-300">
                              {formatINR(item.amount)}
                            </td>
                            <td className="px-3 py-3 text-slate-300">
                              {formatPaymentMethod(item.payment_method)}
                            </td>
                            <td className="whitespace-nowrap py-3 pl-3 text-right text-xs text-slate-400">
                              {formatDateTimeIST(item.recorded_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </AppLayout>
  )
}
