import { useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CalendarDays,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'

import { FormField, Modal } from '../accounts/Modal'
import { formatLongDate } from '../../utils/collections'

export default function CustomerLeaveModal({
  customerName,
  collectionDate,
  unmarkedCount,
  collectedCount,
  existingLeaveCount,
  draftConflicts = [],
  submitting,
  submitError,
  submitConflict,
  refreshingCustomer,
  onClearDrafts,
  onRefreshCustomerData,
  onConfirm,
  onClose,
}) {
  const [reason, setReason] = useState('')
  const [validationError, setValidationError] = useState('')

  const hasDraftConflicts = draftConflicts.length > 0
  const busy = submitting || refreshingCustomer

  const handleSubmit = (event) => {
    event.preventDefault()

    if (busy || hasDraftConflicts) {
      return
    }

    const trimmed = reason.trim()
    if (trimmed.length > 500) {
      setValidationError('Leave reason must be 500 characters or fewer.')
      return
    }

    onConfirm(trimmed || null)
  }

  return (
    <Modal
      title="Mark Customer Leave"
      subtitle={customerName}
      onClose={() => {
        if (!busy) onClose()
      }}
      size="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Customer & Date Summary */}
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="text-slate-400">Customer</span>
            <span className="font-semibold text-white">{customerName}</span>
          </div>

          <div className="flex items-center justify-between gap-2 text-sm">
            <span className="text-slate-400">Collection date</span>
            <span className="inline-flex items-center gap-1.5 font-medium text-amber-300">
              <CalendarDays size={14} />
              {formatLongDate(collectionDate)}
            </span>
          </div>
        </div>

        {/* Eligibility explanation */}
        <div className="rounded-xl border border-amber-500/25 bg-amber-500/10 p-4 space-y-2 text-sm text-amber-100">
          <p className="font-semibold text-amber-300">
            Eligible uncollected accounts will be marked as Leave
          </p>
          <p className="text-xs leading-relaxed text-amber-200/90">
            {unmarkedCount > 0
              ? `${unmarkedCount} unmarked eligible account${
                  unmarkedCount === 1 ? '' : 's'
                } will be marked as Leave.`
              : 'No unmarked eligible accounts are present right now.'}{' '}
            {(collectedCount > 0 || existingLeaveCount > 0) &&
              `Existing ${
                collectedCount > 0
                  ? `${collectedCount} Collected${
                      existingLeaveCount > 0 ? ' and ' : ''
                    }`
                  : ''
              }${
                existingLeaveCount > 0 ? `${existingLeaveCount} Leave` : ''
              } account${
                collectedCount + existingLeaveCount === 1 ? '' : 's'
              } will remain unchanged. `}
            No payment transactions or batches will be created.
          </p>
        </div>

        {/* Conflicting local draft guard */}
        {hasDraftConflicts && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 space-y-3 text-sm text-rose-100">
            <div className="flex items-start gap-2.5">
              <AlertTriangle
                size={18}
                className="mt-0.5 shrink-0 text-amber-400"
              />
              <div className="space-y-1">
                <p className="font-semibold text-rose-200">
                  Unsaved workspace drafts detected
                </p>
                <p className="text-xs leading-relaxed text-rose-200/90">
                  Customer-level Leave cannot be submitted while you have
                  unsaved payment entries or account-level Leave drafts. Cancel
                  to submit those drafts via Review &amp; Submit, or discard
                  them to mark customer-level Leave.
                </p>
              </div>
            </div>

            <ul className="list-disc pl-6 space-y-1 text-xs text-rose-200">
              {draftConflicts.map((conflict) => (
                <li key={conflict.accountId}>
                  <span className="font-semibold">{conflict.accountName}:</span>{' '}
                  {conflict.description}
                </li>
              ))}
            </ul>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                disabled={busy}
                onClick={onClearDrafts}
                className="rounded-xl border border-amber-400/40 bg-amber-500/15 px-3.5 py-2 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25 disabled:opacity-50"
              >
                Discard Drafts &amp; Continue
              </button>
            </div>
          </div>
        )}

        {/* API Error */}
        {submitError && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200 space-y-2.5">
            <div className="flex items-start gap-2.5">
              <AlertCircle
                size={17}
                className="mt-0.5 shrink-0 text-rose-400"
              />
              <p className="text-rose-200">{submitError}</p>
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

        {/* Optional Reason */}
        <FormField
          label="Reason (optional)"
          error={validationError}
          hint="Applies to all unmarked eligible accounts marked as Leave."
        >
          <textarea
            rows={3}
            maxLength={500}
            disabled={busy || hasDraftConflicts}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value)
              if (validationError) setValidationError('')
            }}
            placeholder="e.g. Customer unavailable today, festival holiday"
            className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none disabled:opacity-50"
          />
        </FormField>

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

          <button
            type="submit"
            disabled={busy || hasDraftConflicts}
            className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            {submitting && <LoaderCircle size={15} className="animate-spin" />}
            {submitting ? 'Marking Leave...' : 'Confirm Leave'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
