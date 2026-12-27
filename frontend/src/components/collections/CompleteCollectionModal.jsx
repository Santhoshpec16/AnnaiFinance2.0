import { useState } from 'react'
import {
  AlertCircle,
  Banknote,
  CalendarDays,
  LoaderCircle,
  RefreshCw,
  Smartphone,
} from 'lucide-react'

import { Modal } from '../accounts/Modal'
import {
  formatINR,
  formatLongDate,
  formatPaiseAsINR,
  toPaise,
} from '../../utils/collections'

const PAYMENT_OPTIONS = [
  { value: 'CASH', label: 'Cash', icon: Banknote },
  { value: 'UPI', label: 'GPay', icon: Smartphone },
]

export default function CompleteCollectionModal({
  customerName,
  collectionDate,
  eligibleAccounts = [],
  collectedCount = 0,
  leaveCount = 0,
  submitting,
  submitError,
  submitConflict,
  refreshingCustomer,
  onRefreshCustomerData,
  onPaymentMethodChange,
  onConfirm,
  onClose,
}) {
  const [paymentMethod, setPaymentMethod] = useState('')
  const busy = submitting || refreshingCustomer
  const hasEligible = eligibleAccounts.length > 0

  const totalPaise = eligibleAccounts.reduce((sum, account) => {
    const p = toPaise(account.daily_collection_amount)
    return sum + (p !== null ? p : 0n)
  }, 0n)

  const selectedLabel =
    paymentMethod === 'UPI'
      ? 'GPay'
      : paymentMethod === 'CASH'
        ? 'Cash'
        : ''

  const handleSelectMethod = (method) => {
    if (busy) return
    setPaymentMethod(method)
    if (onPaymentMethodChange) {
      onPaymentMethodChange(method)
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    if (busy || !hasEligible || !paymentMethod) {
      return
    }
    onConfirm(paymentMethod)
  }

  return (
    <Modal
      title="Complete Customer Collection"
      subtitle={customerName}
      onClose={() => {
        if (!busy) onClose()
      }}
      size="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Customer & Date Summary */}
        <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-sm">
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-400">Customer</span>
            <span className="font-semibold text-white">{customerName}</span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-400">Collection date</span>
            <span className="inline-flex items-center gap-1.5 font-medium text-emerald-300">
              <CalendarDays size={14} />
              {formatLongDate(collectionDate)}
            </span>
          </div>
        </div>

        {!hasEligible ? (
          <div className="space-y-2 rounded-xl border border-slate-700 bg-slate-950/70 p-4 text-sm text-slate-300">
            <p className="font-semibold text-white">
              No eligible accounts for collection
            </p>
            <p className="text-xs leading-relaxed text-slate-400">
              {collectedCount > 0 || leaveCount > 0
                ? `All accounts already have a status for this date (${collectedCount} collected, ${leaveCount} on leave).`
                : 'This customer has no unmarked active accounts with a remaining balance for this date.'}
            </p>
          </div>
        ) : (
          <>
            {/* Eligible Accounts Table */}
            <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
              <div className="max-h-52 overflow-y-auto">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 border-b border-slate-800 bg-slate-950 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="px-4 py-2.5">Account</th>
                      <th className="px-4 py-2.5 text-right">Daily Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {eligibleAccounts.map((account) => (
                      <tr key={account.account_id}>
                        <td className="px-4 py-2.5 font-medium text-white">
                          Account #{account.account_number}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold text-emerald-300 tabular-nums">
                          {formatINR(account.daily_collection_amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between border-t border-slate-800 bg-slate-900/90 px-4 py-3 text-sm">
                <span className="font-semibold text-slate-300">
                  Total collection ({eligibleAccounts.length}{' '}
                  {eligibleAccounts.length === 1 ? 'account' : 'accounts'})
                </span>
                <span className="text-base font-bold text-emerald-400 tabular-nums">
                  {formatPaiseAsINR(totalPaise)}
                </span>
              </div>
            </div>

            {/* Single Payment Method Selector */}
            <div className="space-y-2">
              <p className="text-sm font-medium text-slate-300">
                Payment method <span className="text-rose-400">*</span>
              </p>
              <div className="grid grid-cols-2 gap-3">
                {PAYMENT_OPTIONS.map((opt) => {
                  const Icon = opt.icon
                  const selected = paymentMethod === opt.value
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      disabled={busy}
                      onClick={() => handleSelectMethod(opt.value)}
                      className={`flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-semibold transition disabled:opacity-50 ${
                        selected
                          ? 'border-emerald-400 bg-emerald-500/20 text-emerald-200'
                          : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600 hover:text-white'
                      }`}
                    >
                      <Icon size={17} />
                      {opt.label}
                    </button>
                  )
                })}
              </div>
              <p className="text-xs text-slate-500">
                Applies to all eligible accounts in this collection.
              </p>
            </div>

            {/* Clear confirmation summary */}
            {paymentMethod && (
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-100">
                Collect{' '}
                <strong className="text-white">
                  {formatPaiseAsINR(totalPaise)}
                </strong>{' '}
                from all{' '}
                <strong className="text-white">
                  {eligibleAccounts.length}
                </strong>{' '}
                eligible{' '}
                {eligibleAccounts.length === 1 ? 'account' : 'accounts'}{' '}
                belonging to{' '}
                <strong className="text-white">{customerName}</strong> using{' '}
                <strong className="text-emerald-300">{selectedLabel}</strong>?
              </div>
            )}
          </>
        )}

        {/* API Error */}
        {submitError && (
          <div className="space-y-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
            <div className="flex items-start gap-2.5">
              <AlertCircle
                size={17}
                className="mt-0.5 shrink-0 text-rose-400"
              />
              <p>{submitError}</p>
            </div>

            {submitConflict && onRefreshCustomerData && (
              <div className="flex justify-end border-t border-rose-500/20 pt-2">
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

        {/* Actions */}
        <div className="flex items-center justify-end gap-3 pt-1">
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
          >
            Cancel
          </button>

          {hasEligible && (
            <button
              type="submit"
              disabled={busy || !paymentMethod}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
            >
              {submitting && (
                <LoaderCircle size={15} className="animate-spin" />
              )}
              {submitting ? 'Collecting...' : 'Confirm Collection'}
            </button>
          )}
        </div>
      </form>
    </Modal>
  )
}
