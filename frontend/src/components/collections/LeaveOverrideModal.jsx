import { AlertTriangle, CalendarDays } from 'lucide-react'

import { Modal } from '../accounts/Modal'
import { formatAccountName, formatLongDate } from '../../utils/collections'

export default function LeaveOverrideModal({
  account,
  customerName,
  collectionDate,
  onConfirm,
  onClose,
}) {
  const accountDisplayName = formatAccountName(
    customerName,
    account.account_number,
  )

  return (
    <Modal
      title="Override Existing Leave"
      subtitle={accountDisplayName}
      onClose={onClose}
      size="max-w-md"
    >
      <div className="space-y-5">
        <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
          <AlertTriangle
            size={20}
            className="mt-0.5 shrink-0 text-amber-400"
          />
          <div className="space-y-1 text-sm text-amber-100">
            <p className="font-semibold text-amber-300">
              This account is currently marked as Leave
            </p>
            <p className="text-amber-200/90 leading-relaxed">
              Recording a payment will override the existing Leave status for{' '}
              <span className="font-medium text-white">
                {accountDisplayName}
              </span>{' '}
              on{' '}
              <span className="font-medium text-white">
                {formatLongDate(collectionDate)}
              </span>
              .
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2 text-sm">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Collection date</span>
            <span className="inline-flex items-center gap-1.5 text-slate-200">
              <CalendarDays size={14} className="text-slate-400" />
              {formatLongDate(collectionDate)}
            </span>
          </div>

          {account.leave_reason && (
            <div className="pt-1 border-t border-slate-800">
              <span className="block text-xs text-slate-500 mb-1">
                Existing leave reason
              </span>
              <p className="text-slate-300">{account.leave_reason}</p>
            </div>
          )}
        </div>

        <p className="text-xs text-slate-400">
          You can enter the payment amount and method next. The Leave status
          will only change once you review and submit.
        </p>

        <div className="flex items-center justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
          >
            Cancel
          </button>

          <button
            type="button"
            onClick={() => onConfirm(account.account_id)}
            className="rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
          >
            Continue to Payment
          </button>
        </div>
      </div>
    </Modal>
  )
}
