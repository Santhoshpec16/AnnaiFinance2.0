import { useState } from 'react'
import { CalendarDays } from 'lucide-react'

import { FormField, Modal } from '../accounts/Modal'
import { formatAccountName, formatLongDate } from '../../utils/collections'

export default function LeaveMarkModal({
  account,
  customerName,
  collectionDate,
  initialReason = '',
  onConfirm,
  onClose,
}) {
  const [reason, setReason] = useState(initialReason)
  const [error, setError] = useState('')

  const handleSubmit = (event) => {
    event.preventDefault()

    const trimmed = reason.trim()
    if (trimmed.length > 500) {
      setError('Leave reason must be 500 characters or fewer.')
      return
    }

    onConfirm(account.account_id, trimmed)
  }

  const accountDisplayName = formatAccountName(
    customerName,
    account.account_number,
  )

  return (
    <Modal
      title="Mark Account as Leave"
      subtitle={accountDisplayName}
      onClose={onClose}
      size="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <div className="flex items-center justify-between text-sm">
            <span className="text-slate-400">Account</span>
            <span className="font-semibold text-white">
              {accountDisplayName}
            </span>
          </div>

          <div className="flex items-center justify-between text-sm">
            <span className="text-slate-400">Collection date</span>
            <span className="inline-flex items-center gap-1.5 font-medium text-amber-300">
              <CalendarDays size={14} />
              {formatLongDate(collectionDate)}
            </span>
          </div>
        </div>

        <FormField
          label="Reason (optional)"
          error={error}
          hint="Leave will be recorded only after you review and submit."
        >
          <textarea
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value)
              if (error) setError('')
            }}
            placeholder="e.g. Shop closed, customer requested leave"
            className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
          />
        </FormField>

        <div className="flex items-center justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
          >
            Cancel
          </button>

          <button
            type="submit"
            className="rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400"
          >
            Confirm Leave
          </button>
        </div>
      </form>
    </Modal>
  )
}
