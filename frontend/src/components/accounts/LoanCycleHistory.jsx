import { useState } from 'react'
import { CalendarDays, ChevronDown, ChevronUp, History } from 'lucide-react'

import { formatDate, formatINR, formatReferenceNumber } from '../../utils/accounts'
import { StatusBadge } from './Modal'

const formatDaysValue = (value) => {
  if (value === null || value === undefined) return '—'
  return `${value} ${Number(value) === 1 ? 'day' : 'days'}`
}

export default function LoanCycleHistory({
  history = [],
  currentCycleId = null,
}) {
  const [expandedCycles, setExpandedCycles] = useState({})

  const toggleCycleMetrics = (cycleId) => {
    setExpandedCycles((previous) => ({
      ...previous,
      [cycleId]: !previous[cycleId],
    }))
  }
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
          <History size={14} className="text-slate-400" />
          Loan history ({history.length})
        </h4>
      </div>

      {history.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-5 text-center text-sm text-slate-500">
          No loans recorded for this account.
        </div>
      ) : (
        <div className="relative space-y-3 before:absolute before:bottom-4 before:left-4 before:top-4 before:w-px before:bg-slate-800">
          {history.map((item) => {
            const cycle = item?.loan_cycle
            const closure = item?.closure || null

            if (!cycle) return null

            const isActive =
              cycle.status === 'ACTIVE' || cycle.id === currentCycleId

            const dailyCollection = cycle.daily_collection_amount
            const historicalSummary = item?.financial_summary || null
            const isMetricsExpanded = Boolean(expandedCycles[cycle.id])

            return (
              <div key={cycle.id} className="relative pl-10">
                <span
                  className={`absolute left-2.5 top-5 h-3 w-3 rounded-full border-2 ${
                    isActive
                      ? 'border-emerald-300 bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.7)]'
                      : 'border-slate-600 bg-slate-800'
                  }`}
                />

                <div
                  className={`rounded-xl border p-4 transition ${
                    isActive
                      ? 'border-emerald-500/40 bg-emerald-500/5'
                      : 'border-slate-800 bg-slate-950/80'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-white">
                        Loan #{cycle.cycle_number}
                      </span>

                      <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-300">
                        Reference No:{' '}
                        {formatReferenceNumber(
                          cycle.reference_year,
                          cycle.reference_number,
                        )}
                      </span>

                      <StatusBadge status={cycle.status} />

                      {isActive && (
                        <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                          Current active loan
                        </span>
                      )}
                    </div>

                    <span className="flex items-center gap-1.5 text-xs text-slate-400">
                      <CalendarDays size={13} className="text-slate-500" />
                      Disbursed: {formatDate(cycle.disbursement_date)}
                    </span>
                  </div>

                  <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                    <div>
                      <p className="text-slate-500">Principal</p>
                      <p className="mt-0.5 font-semibold text-slate-200">
                        {formatINR(cycle.principal_amount)}
                      </p>
                    </div>

                    <div>
                      <p className="text-slate-500">Duration</p>
                      <p className="mt-0.5 font-semibold text-slate-200">
                        {formatDaysValue(cycle.duration_days)}
                      </p>
                    </div>

                    <div>
                      <p className="text-slate-500">Interest rate</p>
                      <p className="mt-0.5 font-semibold text-slate-200">
                        {cycle.interest_rate}%
                      </p>
                    </div>

                    <div>
                      <p className="text-slate-500">Daily collection</p>
                      <p className="mt-0.5 font-semibold text-slate-200">
                        {dailyCollection !== null && dailyCollection !== undefined
                          ? formatINR(dailyCollection)
                          : '—'}
                      </p>
                    </div>
                  </div>

                  {(cycle.upfront_interest !== undefined ||
                    cycle.net_handover_amount !== undefined ||
                    cycle.disbursement_method) && (
                    <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
                      {cycle.upfront_interest !== undefined && (
                        <span>
                          Upfront interest:{' '}
                          <span className="text-slate-300">
                            {formatINR(cycle.upfront_interest)}
                          </span>
                        </span>
                      )}
                      {cycle.net_handover_amount !== undefined && (
                        <span>
                          Net handover:{' '}
                          <span className="text-slate-300">
                            {formatINR(cycle.net_handover_amount)}
                          </span>
                        </span>
                      )}
                      {cycle.disbursement_method && (
                        <span>
                          Method:{' '}
                          <span className="text-slate-300">
                            {cycle.disbursement_method}
                          </span>
                        </span>
                      )}
                    </div>
                  )}

                  {closure && (
                    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/90 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-slate-400">
                            Closure:
                          </span>
                          <StatusBadge
                            status={closure.closure_type}
                            variant="closure"
                          />
                        </div>

                        <span className="text-slate-400">
                          Closed on: {formatDate(closure.closure_date)}
                        </span>
                      </div>

                      {closure.notes && (
                        <p className="mt-2 text-slate-300">
                          <span className="text-slate-500">Notes: </span>
                          {closure.notes}
                        </p>
                      )}
                    </div>
                  )}

                  {!isActive && historicalSummary && (
                    <div className="mt-3 border-t border-slate-800/80 pt-2.5">
                      <button
                        type="button"
                        onClick={() => toggleCycleMetrics(cycle.id)}
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400 transition hover:text-emerald-300"
                      >
                        {isMetricsExpanded ? (
                          <ChevronUp size={14} />
                        ) : (
                          <ChevronDown size={14} />
                        )}
                        {isMetricsExpanded
                          ? 'Hide financial metrics'
                          : 'View financial metrics'}
                      </button>

                      {isMetricsExpanded && (
                        <div className="mt-2.5 grid grid-cols-2 gap-2.5 rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-xs sm:grid-cols-3">
                          <div>
                            <p className="text-slate-500">Total collected</p>
                            <p className="mt-0.5 font-semibold text-emerald-300">
                              {formatINR(historicalSummary.total_collected)}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">
                              Outstanding balance
                            </p>
                            <p
                              className={`mt-0.5 font-semibold ${
                                Number(
                                  historicalSummary.outstanding_principal,
                                ) > 0
                                  ? 'text-amber-300'
                                  : 'text-slate-200'
                              }`}
                            >
                              {formatINR(
                                historicalSummary.outstanding_principal,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">Total leave days</p>
                            <p className="mt-0.5 font-semibold text-slate-200">
                              {formatDaysValue(
                                historicalSummary.total_leave_days,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">
                              Cycle elapsed span
                            </p>
                            <p className="mt-0.5 font-semibold text-slate-200">
                              {formatDaysValue(
                                historicalSummary.actual_elapsed_days,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">
                              Days beyond duration
                            </p>
                            <p className="mt-0.5 font-semibold text-slate-200">
                              {formatDaysValue(
                                historicalSummary.days_beyond_duration,
                              )}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">
                              Actual completion date
                            </p>
                            <p className="mt-0.5 font-semibold text-slate-200">
                              {historicalSummary.actual_completion_date
                                ? formatDate(
                                    historicalSummary.actual_completion_date,
                                  )
                                : 'Not completed yet'}
                            </p>
                          </div>

                          <div>
                            <p className="text-slate-500">
                              Actual repayment duration
                            </p>
                            <p className="mt-0.5 font-semibold text-slate-200">
                              {historicalSummary.actual_repayment_duration_days !==
                                null &&
                              historicalSummary.actual_repayment_duration_days !==
                                undefined
                                ? formatDaysValue(
                                    historicalSummary.actual_repayment_duration_days,
                                  )
                                : 'Not completed'}
                            </p>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
