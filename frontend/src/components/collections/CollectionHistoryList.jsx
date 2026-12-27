import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  History,
  PenLine,
  RefreshCw,
} from 'lucide-react'

import {
  formatAccountName,
  formatDateTime,
  formatINR,
  formatShortDate,
} from '../../utils/collections'

function getPaymentMethodLabel(paymentMethod) {
  if (paymentMethod === 'CASH') return 'Cash'
  if (paymentMethod === 'UPI') return 'GPay'
  return paymentMethod || '—'
}

const getItemKey = (item) => item.activity_id

function getLeaveStatusLabel(status) {
  if (status === 'LEAVE') return 'LEAVE'
  if (status === 'CORRECTED') return 'CORRECTED'
  if (status === 'REMOVED') return 'REMOVED'
  return status || '—'
}

function ActivityTypeBadge({ activityType }) {
  const isLeave = activityType === 'LEAVE'

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${
        isLeave
          ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
          : 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300'
      }`}
    >
      {isLeave ? 'Leave' : 'Payment'}
    </span>
  )
}

function PaymentMethodBadge({ paymentMethod }) {
  const isCash = paymentMethod === 'CASH'
  const isUpi = paymentMethod === 'UPI'

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${
        isCash
          ? 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300'
          : isUpi
            ? 'border-sky-500/25 bg-sky-500/10 text-sky-300'
            : 'border-slate-700 bg-slate-800 text-slate-300'
      }`}
    >
      {getPaymentMethodLabel(paymentMethod)}
    </span>
  )
}

function CorrectionStatusBadge({ status }) {
  const isEffective = status === 'EFFECTIVE'
  const isSuperseded = status === 'SUPERSEDED'

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${
        isEffective
          ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
          : isSuperseded
            ? 'border-amber-500/30 bg-amber-500/15 text-amber-300'
            : 'border-slate-700 bg-slate-800 text-slate-300'
      }`}
    >
      {isEffective ? 'FINAL' : isSuperseded ? 'REPLACED' : status || '—'}
    </span>
  )
}

function LeaveStatusBadge({ status }) {
  const label = getLeaveStatusLabel(status)

  let badgeClass = 'border-slate-700 bg-slate-800 text-slate-300'
  if (status === 'LEAVE') {
    badgeClass = 'border-amber-500/30 bg-amber-500/15 text-amber-300'
  } else if (status === 'CORRECTED') {
    badgeClass = 'border-sky-500/30 bg-sky-500/15 text-sky-300'
  } else if (status === 'REMOVED') {
    badgeClass = 'border-slate-600/50 bg-slate-800/90 text-slate-300'
  }

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${badgeClass}`}
    >
      {label}
    </span>
  )
}

function getPaymentCorrectionHint(item) {
  if (item?.leave_conversion) {
    const leaveReasonText = item.leave_conversion.leave_reason
      ? ` · Leave: ${item.leave_conversion.leave_reason}`
      : ''
    return {
      label: 'Converted to Leave',
      title: `${item.leave_conversion.reason || 'Payment converted into Leave'}${leaveReasonText}`,
      isLeaveConversion: true,
    }
  }
  if (item?.correction_as_original) {
    return {
      label: 'Replaced by correction',
      title: item.correction_as_original.reason || 'Superseded by correction',
      isLeaveConversion: false,
    }
  }
  if (item?.correction_as_replacement) {
    return {
      label: 'Correction replacement',
      title:
        item.correction_as_replacement.reason ||
        'Created as a replacement payment',
      isLeaveConversion: false,
    }
  }
  return null
}

export default function CollectionHistoryList({
  items,
  totalCount,
  limit,
  offset,
  loading,
  error,
  dateRangeError,
  customerName,
  scopeLabel,
  onRetry,
  onPreviousPage,
  onNextPage,
  onCorrectPayment = null,
}) {
  const effectiveLimit = Number(limit) > 0 ? Number(limit) : 25
  const safeTotalCount = Math.max(0, Number(totalCount) || 0)
  const safeOffset = Math.max(0, Number(offset) || 0)

  const hasPrevious = safeOffset > 0
  const hasNext = safeOffset + effectiveLimit < safeTotalCount

  const rangeStart =
    safeTotalCount === 0 || items.length === 0 ? 0 : safeOffset + 1
  const rangeEnd =
    safeTotalCount === 0 || items.length === 0
      ? 0
      : Math.min(safeOffset + items.length, safeTotalCount)

  return (
    <section
      aria-label="Collection activity history"
      className="space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white">
            Activity — {scopeLabel}
          </h2>
          <p className="text-xs text-slate-400">
            Payments and Leave records ordered newest first by collection date
          </p>
        </div>

        {!loading && !error && !dateRangeError && safeTotalCount > 0 && (
          <span className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
            Showing {rangeStart}–{rangeEnd} of {safeTotalCount}
          </span>
        )}
      </div>

      {dateRangeError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center text-sm text-rose-200">
          Fix the collection date range above to load history.
        </div>
      ) : loading ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center">
          <RefreshCw
            size={24}
            className="mx-auto animate-spin text-emerald-400"
          />
          <p className="mt-3 text-sm text-slate-400">
            Loading collection history...
          </p>
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex flex-col items-start justify-between gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-5 text-sm text-rose-200 sm:flex-row sm:items-center"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle size={18} className="mt-0.5 shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-rose-400/30 bg-rose-500/20 px-4 py-2 text-xs font-semibold text-rose-100 transition hover:bg-rose-500/30"
          >
            <RefreshCw size={14} />
            Retry
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-800 text-slate-400">
            <History size={22} />
          </div>
          <p className="mt-4 text-sm font-medium text-white">
            No collection activity found.
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Try adjusting the collection date range or payment method filter.
          </p>
        </div>
      ) : (
        <>
          {/* Desktop table */}
          <div className="hidden md:block overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 bg-slate-900/90 text-xs uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-4 py-3.5 font-semibold">
                      Collection Date
                    </th>
                    <th className="px-4 py-3.5 font-semibold">Recorded At</th>
                    <th className="px-4 py-3.5 font-semibold">Account</th>
                    <th className="px-4 py-3.5 font-semibold">Loan</th>
                    <th className="px-4 py-3.5 font-semibold">Activity</th>
                    <th className="px-4 py-3.5 text-right font-semibold">
                      Amount
                    </th>
                    <th className="px-4 py-3.5 font-semibold">Method</th>
                    <th className="px-4 py-3.5 font-semibold">Recorded By</th>
                    <th className="px-4 py-3.5 font-semibold">Status</th>
                    {onCorrectPayment && (
                      <th className="px-4 py-3.5 text-right font-semibold">
                        Action
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {items.map((item) => {
                    const isLeave = item.activity_type === 'LEAVE'
                    const isSupersededPayment =
                      !isLeave && item.correction_status === 'SUPERSEDED'
                    const isEffectivePayment =
                      !isLeave && item.correction_status === 'EFFECTIVE'
                    const isMutedLeave =
                      isLeave &&
                      (item.status === 'CORRECTED' || item.status === 'REMOVED')
                    const correctionHint = !isLeave
                      ? getPaymentCorrectionHint(item)
                      : null
                    const recordedTimestamp =
                      item.recorded_at ?? item.collected_at

                    return (
                      <tr
                        key={getItemKey(item)}
                        className={`transition hover:bg-slate-800/40 ${
                          isSupersededPayment || isMutedLeave
                            ? 'bg-slate-950/35 text-slate-400'
                            : ''
                        }`}
                      >
                        <td className="whitespace-nowrap px-4 py-3.5 font-medium text-white">
                          {formatShortDate(item.collection_date)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-300">
                          {formatDateTime(recordedTimestamp)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 font-medium text-slate-200">
                          {formatAccountName(
                            customerName,
                            item.account_number
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-slate-300">
                          {item.cycle_number !== null &&
                          item.cycle_number !== undefined
                            ? `Loan #${item.cycle_number}`
                            : '—'}
                        </td>
                        <td className="px-4 py-3.5">
                          <div className="flex flex-col items-start gap-1">
                            <ActivityTypeBadge
                              activityType={
                                isLeave ? 'LEAVE' : 'PAYMENT'
                              }
                            />
                            {isLeave && item.leave_reason && (
                              <span
                                title={item.leave_reason}
                                className="max-w-[180px] truncate text-[11px] text-slate-400"
                              >
                                {item.leave_reason}
                              </span>
                            )}
                          </div>
                        </td>
                        <td
                          className={`whitespace-nowrap px-4 py-3.5 text-right font-semibold ${
                            isLeave
                              ? 'text-slate-500'
                              : isSupersededPayment
                                ? 'text-slate-400'
                                : 'text-white'
                          }`}
                        >
                          {isLeave ? '—' : formatINR(item.amount)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-slate-500">
                          {isLeave ? (
                            '—'
                          ) : (
                            <PaymentMethodBadge
                              paymentMethod={item.payment_method}
                            />
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-slate-300">
                          {item.created_by_name || '—'}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5">
                          {isLeave ? (
                            <LeaveStatusBadge status={item.status} />
                          ) : (
                            <div className="flex flex-col items-start gap-1">
                              <CorrectionStatusBadge
                                status={item.correction_status}
                              />
                              {correctionHint && (
                                <span
                                  title={correctionHint.title}
                                  className={`text-[11px] ${
                                    correctionHint.isLeaveConversion
                                      ? 'font-medium text-amber-300'
                                      : 'text-slate-400'
                                  }`}
                                >
                                  {correctionHint.label}
                                </span>
                              )}
                            </div>
                          )}
                        </td>
                        {onCorrectPayment && (
                          <td className="whitespace-nowrap px-4 py-3.5 text-right">
                            {isEffectivePayment ? (
                              <button
                                type="button"
                                onClick={() => onCorrectPayment(item)}
                                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-xs font-semibold text-amber-300 transition hover:border-amber-400/50 hover:bg-amber-500/20"
                              >
                                <PenLine size={12} />
                                Correct
                              </button>
                            ) : (
                              <span className="text-xs text-slate-600">—</span>
                            )}
                          </td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Mobile cards */}
          <div className="space-y-3 md:hidden">
            {items.map((item) => {
              const isLeave = item.activity_type === 'LEAVE'
              const isSupersededPayment =
                !isLeave && item.correction_status === 'SUPERSEDED'
              const isEffectivePayment =
                !isLeave && item.correction_status === 'EFFECTIVE'
              const isMutedLeave =
                isLeave &&
                (item.status === 'CORRECTED' || item.status === 'REMOVED')
              const correctionHint = !isLeave
                ? getPaymentCorrectionHint(item)
                : null
              const recordedTimestamp = item.recorded_at ?? item.collected_at

              return (
                <article
                  key={getItemKey(item)}
                  className={`rounded-2xl border p-4 ${
                    isSupersededPayment || isMutedLeave
                      ? 'border-amber-500/20 bg-slate-900/60'
                      : 'border-slate-800 bg-slate-900'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-white">
                          {formatShortDate(item.collection_date)}
                        </p>
                        <ActivityTypeBadge
                          activityType={isLeave ? 'LEAVE' : 'PAYMENT'}
                        />
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {formatAccountName(customerName, item.account_number)}{' '}
                        ·{' '}
                        {item.cycle_number !== null &&
                        item.cycle_number !== undefined
                          ? `Loan #${item.cycle_number}`
                          : 'Loan —'}
                      </p>
                    </div>

                    {isLeave ? (
                      <LeaveStatusBadge status={item.status} />
                    ) : (
                      <CorrectionStatusBadge status={item.correction_status} />
                    )}
                  </div>

                  {isLeave ? (
                    item.leave_reason && (
                      <div className="mt-3 rounded-xl border border-slate-800/80 bg-slate-950/50 px-3 py-2 text-xs text-slate-300">
                        <span className="text-slate-500">Reason: </span>
                        {item.leave_reason}
                      </div>
                    )
                  ) : (
                    <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-3">
                      <div className="flex items-center justify-between gap-3">
                        <span
                          className={`text-base font-bold ${
                            isSupersededPayment
                              ? 'text-slate-400'
                              : 'text-white'
                          }`}
                        >
                          {formatINR(item.amount)}
                        </span>
                        <PaymentMethodBadge
                          paymentMethod={item.payment_method}
                        />
                      </div>
                      {correctionHint && (
                        <p
                          className={`text-[11px] ${
                            correctionHint.isLeaveConversion
                              ? 'font-medium text-amber-300'
                              : 'text-slate-400'
                          }`}
                        >
                          {correctionHint.label}
                          {correctionHint.title
                            ? ` — ${correctionHint.title}`
                            : ''}
                        </p>
                      )}
                    </div>
                  )}

                  <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3 text-xs">
                    <div>
                      <dt className="text-slate-500">Recorded At</dt>
                      <dd className="mt-0.5 text-slate-300">
                        {formatDateTime(recordedTimestamp)}
                      </dd>
                    </div>
                    <div className="text-right">
                      <dt className="text-slate-500">Recorded By</dt>
                      <dd className="mt-0.5 text-slate-300">
                        {item.created_by_name || '—'}
                      </dd>
                    </div>
                  </dl>

                  {onCorrectPayment && isEffectivePayment && (
                    <div className="mt-3 border-t border-slate-800/80 pt-3">
                      <button
                        type="button"
                        onClick={() => onCorrectPayment(item)}
                        className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-300 transition hover:border-amber-400/50 hover:bg-amber-500/20"
                      >
                        <PenLine size={13} />
                        Correct / Convert to Leave
                      </button>
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        </>
      )}

      {/* Server-side Pagination */}
      {!dateRangeError && safeTotalCount > 0 && (
        <div className="flex flex-col items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 sm:flex-row">
          <p className="text-xs text-slate-400">
            Showing <span className="font-semibold text-white">{rangeStart}</span>
            –<span className="font-semibold text-white">{rangeEnd}</span> of{' '}
            <span className="font-semibold text-white">{safeTotalCount}</span>
          </p>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onPreviousPage}
              disabled={loading || !hasPrevious}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <ChevronLeft size={14} />
              Previous
            </button>
            <button
              type="button"
              onClick={onNextPage}
              disabled={loading || !hasNext}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
            >
              Next
              <ChevronRight size={14} />
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
