import {
  AlertCircle,
  CalendarDays,
  LoaderCircle,
  RefreshCw,
  UserRound,
  X,
} from 'lucide-react'

import CollectionStatusBadge from './CollectionStatusBadge'
import {
  formatAccountName,
  formatINR,
  formatLongDate,
  formatPaiseAsINR,
} from '../../utils/collections'

function PaymentSection({
  title,
  items,
  customerName,
  isAdditionalSection = false,
}) {
  if (items.length === 0) return null

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {title} ({items.length})
        </h4>
        {isAdditionalSection && (
          <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
            Added on existing Collected accounts
          </span>
        )}
      </div>

      {/* Desktop table */}
      <div className="hidden sm:block overflow-hidden rounded-xl border border-slate-800">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-800/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Account</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium text-right">Amount</th>
                <th className="px-4 py-3 font-medium">Method</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 bg-slate-900/40">
              {items.map((item) => {
                const accountName = formatAccountName(
                  customerName,
                  item.account.account_number,
                )

                return (
                  <tr key={item.account.account_id}>
                    <td className="px-4 py-3 font-medium text-white">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span>{accountName}</span>
                        {item.isHidden && (
                          <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                            Hidden by filter
                          </span>
                        )}
                      </div>
                      {isAdditionalSection && (
                        <p className="mt-0.5 text-xs text-slate-400">
                          Already collected today:{' '}
                          {formatINR(item.account.collected_today)} (
                          {item.account.transactions_today}{' '}
                          {item.account.transactions_today === 1
                            ? 'txn'
                            : 'txns'}
                          )
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <CollectionStatusBadge
                          status="COLLECTED"
                          labelOverride={
                            isAdditionalSection
                              ? 'Additional Payment'
                              : 'Payment'
                          }
                        />
                        {item.isLeaveOverride && (
                          <span className="text-[11px] text-amber-300">
                            (Overrides Leave)
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-emerald-400">
                      {formatPaiseAsINR(item.amountPaise)}
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {item.paymentMethod}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Mobile stacked summary cards */}
      <div className="sm:hidden space-y-2.5">
        {items.map((item) => {
          const accountName = formatAccountName(
            customerName,
            item.account.account_number,
          )

          return (
            <div
              key={item.account.account_id}
              className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5 space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold text-white">
                    {accountName}
                  </span>
                  {item.isHidden && (
                    <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                      Hidden by filter
                    </span>
                  )}
                </div>
                <CollectionStatusBadge
                  status="COLLECTED"
                  labelOverride={
                    isAdditionalSection ? 'Additional Payment' : 'Payment'
                  }
                />
              </div>

              {isAdditionalSection && (
                <p className="text-xs text-slate-400">
                  Already collected today:{' '}
                  {formatINR(item.account.collected_today)} (
                  {item.account.transactions_today}{' '}
                  {item.account.transactions_today === 1 ? 'txn' : 'txns'})
                </p>
              )}

              <div className="flex items-center justify-between text-sm">
                <span className="text-slate-400">
                  Method:{' '}
                  <span className="text-slate-200">{item.paymentMethod}</span>
                </span>
                <span className="font-semibold text-emerald-400">
                  {formatPaiseAsINR(item.amountPaise)}
                </span>
              </div>
              {item.isLeaveOverride && (
                <p className="text-xs text-amber-300">
                  Overrides existing Leave status
                </p>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default function CollectionReviewModal({
  customerName,
  collectionDate,
  paymentItems,
  leaveItems,
  totalPaymentPaise,
  submitting,
  submitError,
  submitConflict,
  refreshingCustomer,
  refreshCustomerError,
  onRefreshCustomerData,
  onBackToEdit,
  onConfirmSubmit,
  onClose,
}) {
  const regularPayments = paymentItems.filter(
    (item) => !item.isAdditionalPayment,
  )
  const additionalPayments = paymentItems.filter(
    (item) => item.isAdditionalPayment,
  )

  const hasPayments = paymentItems.length > 0
  const hasLeaves = leaveItems.length > 0
  const hiddenCount =
    paymentItems.filter((item) => item.isHidden).length +
    leaveItems.filter((item) => item.isHidden).length
  const busy = submitting || refreshingCustomer

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/75 sm:p-4 backdrop-blur-sm"
      onMouseDown={(event) => {
        if (!busy && event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <div className="relative flex h-[92vh] sm:h-auto sm:max-h-[90vh] w-full max-w-2xl flex-col rounded-t-2xl sm:rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        {/* Submitting loading overlay */}
        {submitting && (
          <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-3 rounded-t-2xl sm:rounded-2xl bg-slate-950/85 backdrop-blur-xs">
            <LoaderCircle size={32} className="animate-spin text-emerald-400" />
            <p className="text-base font-semibold text-white">
              Recording collection...
            </p>
            <p className="text-xs text-slate-400">
              Please wait, do not close or refresh this page.
            </p>
          </div>
        )}

        {/* Header */}
        <div className="flex shrink-0 items-start justify-between border-b border-slate-800 px-5 py-4 sm:px-6 sm:py-5">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Review Collection Submission
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Confirm account actions before saving.
            </p>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-800 hover:text-white disabled:opacity-40"
            aria-label="Close review modal"
          >
            <X size={19} />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-5">
          {/* Customer & Date meta */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="flex items-center gap-2.5">
              <UserRound size={17} className="shrink-0 text-emerald-400" />
              <div className="min-w-0">
                <p className="text-xs text-slate-500">Customer</p>
                <p className="truncate text-sm font-semibold text-white">
                  {customerName}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <CalendarDays size={17} className="shrink-0 text-emerald-400" />
              <div>
                <p className="text-xs text-slate-500">Collection Date</p>
                <p className="text-sm font-semibold text-white">
                  {formatLongDate(collectionDate)}
                </p>
              </div>
            </div>
          </div>

          {/* Error / 409 conflict banner */}
          {submitError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200 space-y-3">
              <div className="flex items-start gap-2.5">
                <AlertCircle
                  size={18}
                  className="mt-0.5 shrink-0 text-rose-400"
                />
                <div className="min-w-0">
                  <p className="font-semibold text-rose-300">
                    {submitConflict
                      ? 'Collection status conflict'
                      : 'Submission not completed'}
                  </p>
                  <p className="mt-0.5 text-rose-200/90">{submitError}</p>
                  {submitConflict && (
                    <p className="mt-1.5 text-xs text-rose-200/80">
                      Your draft entries are preserved. Refresh customer data to
                      load the latest server statuses and review any changes.
                    </p>
                  )}
                </div>
              </div>

              {submitConflict && onRefreshCustomerData && (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-rose-500/20 pt-2.5">
                  {refreshCustomerError ? (
                    <span className="text-xs text-amber-300">
                      {refreshCustomerError}
                    </span>
                  ) : (
                    <span className="text-xs text-rose-200/75">
                      Reload account statuses without losing your entries
                    </span>
                  )}

                  <button
                    type="button"
                    disabled={busy}
                    onClick={onRefreshCustomerData}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25 disabled:opacity-50"
                  >
                    <RefreshCw
                      size={13}
                      className={refreshingCustomer ? 'animate-spin' : ''}
                    />
                    {refreshingCustomer
                      ? 'Refreshing...'
                      : 'Refresh Customer Data'}
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Prepared actions summary header */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Prepared Actions ({paymentItems.length + leaveItems.length})
            </h3>
            {hiddenCount > 0 && (
              <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
                Includes {hiddenCount} hidden by filter
              </span>
            )}
          </div>

          <PaymentSection
            title="Payments"
            items={regularPayments}
            customerName={customerName}
          />

          <PaymentSection
            title="Additional Payments"
            items={additionalPayments}
            customerName={customerName}
            isAdditionalSection
          />

          {/* Leave actions section */}
          {leaveItems.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Leave Actions ({leaveItems.length})
              </h4>

              <div className="hidden sm:block overflow-hidden rounded-xl border border-slate-800">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-800/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-3 font-medium">Account</th>
                        <th className="px-4 py-3 font-medium">Action</th>
                        <th className="px-4 py-3 font-medium">Reason</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 bg-slate-900/40">
                      {leaveItems.map((item) => (
                        <tr key={item.account.account_id}>
                          <td className="px-4 py-3 font-medium text-white">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span>
                                {formatAccountName(
                                  customerName,
                                  item.account.account_number,
                                )}
                              </span>
                              {item.isHidden && (
                                <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                                  Hidden by filter
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <CollectionStatusBadge status="LEAVE" />
                          </td>
                          <td className="px-4 py-3 text-slate-400">
                            {item.reason ? item.reason : 'No reason specified'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="sm:hidden space-y-2.5">
                {leaveItems.map((item) => (
                  <div
                    key={item.account.account_id}
                    className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-white">
                          {formatAccountName(
                            customerName,
                            item.account.account_number,
                          )}
                        </span>
                        {item.isHidden && (
                          <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                            Hidden by filter
                          </span>
                        )}
                      </div>
                      <CollectionStatusBadge status="LEAVE" />
                    </div>
                    <p className="text-xs text-slate-400">
                      {item.reason || 'No reason specified'}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Total bar */}
          <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-4 py-3.5">
            <div>
              <p className="text-xs text-slate-400">Total Payment Amount</p>
              <p className="text-xs text-slate-500">
                {hasPayments && hasLeaves
                  ? `${paymentItems.length} payment${paymentItems.length === 1 ? '' : 's'} & ${leaveItems.length} leave${leaveItems.length === 1 ? '' : 's'}`
                  : hasPayments
                    ? `${paymentItems.length} payment${paymentItems.length === 1 ? '' : 's'}`
                    : `${leaveItems.length} leave${leaveItems.length === 1 ? '' : 's'} (no payments)`}
              </p>
            </div>
            <p className="text-xl font-bold text-emerald-400">
              {formatPaiseAsINR(totalPaymentPaise)}
            </p>
          </div>
        </div>

        {/* Fixed bottom action footer */}
        <div className="flex shrink-0 items-center justify-between gap-3 border-t border-slate-800 bg-slate-900 px-5 py-4 sm:px-6 sm:rounded-b-2xl">
          <button
            type="button"
            disabled={busy}
            onClick={onBackToEdit}
            className="flex-1 sm:flex-none rounded-xl border border-slate-700 px-4 py-3 sm:py-2.5 text-sm font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-40"
          >
            Back to Edit
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={onConfirmSubmit}
            className="flex-1 sm:flex-none rounded-xl bg-emerald-500 px-5 py-3 sm:py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            {submitError ? 'Retry & Submit' : 'Confirm & Submit'}
          </button>
        </div>
      </div>
    </div>
  )
}
