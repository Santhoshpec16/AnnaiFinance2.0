import { useMemo, useState } from 'react'
import { Calendar, CheckCircle2 } from 'lucide-react'
import { FormField, Modal } from '../accounts/Modal'
import { completeChitAuction, rescheduleChitAuction } from '../../api/chit'
import { formatDate, getErrorMessage } from '../../utils/reports'
import { ChitStatusBadge } from './ChitGroupsOverview'

export default function ChitAuctionsPanel({
  groupDetail,
  onMutated,
  onFeedback,
}) {
  const isCompletedGroup = groupDetail.status === 'COMPLETED'
  const isActiveGroup = groupDetail.status === 'ACTIVE'

  const auctions = useMemo(
    () =>
      [...(groupDetail.auctions || [])].sort(
        (a, b) => a.cycle_number - b.cycle_number
      ),
    [groupDetail.auctions]
  )

  const activePeriod = useMemo(
    () => (groupDetail.periods || []).find((p) => p.status === 'ACTIVE') || null,
    [groupDetail.periods]
  )

  const [rescheduleTarget, setRescheduleTarget] = useState(null)
  const [newScheduledDate, setNewScheduledDate] = useState('')
  const [completeTarget, setCompleteTarget] = useState(null)
  const [actualDate, setActualDate] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [modalError, setModalError] = useState('')

  const handleReschedule = async (e) => {
    e.preventDefault()
    if (!rescheduleTarget) return
    setModalError('')
    setSubmitting(true)
    try {
      await rescheduleChitAuction(groupDetail.id, rescheduleTarget.cycle_number, {
        scheduled_auction_date: newScheduledDate,
      })
      const cycle = rescheduleTarget.cycle_number
      setRescheduleTarget(null)
      onFeedback(
        'success',
        `Auction cycle ${cycle} rescheduled to ${formatDate(newScheduledDate)}.`
      )
      await onMutated()
    } catch (err) {
      setModalError(getErrorMessage(err, 'Could not reschedule auction.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleComplete = async (e) => {
    e.preventDefault()
    if (!completeTarget) return
    setModalError('')
    setSubmitting(true)
    try {
      await completeChitAuction(groupDetail.id, completeTarget.cycle_number, {
        actual_auction_date: actualDate,
      })
      const cycle = completeTarget.cycle_number
      setCompleteTarget(null)
      onFeedback(
        'success',
        `Auction cycle ${cycle} completed on ${formatDate(actualDate)}.`
      )
      await onMutated()
    } catch (err) {
      setModalError(getErrorMessage(err, 'Could not complete auction.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-sm text-slate-300">
        {isCompletedGroup
          ? 'This group is completed. Auction history is read-only.'
          : 'Cycle 0 is the initial boundary auction. Only future scheduled auctions can be rescheduled, and only the auction for the active period can be completed.'}
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Cycle</th>
              <th className="px-4 py-3">Scheduled Date</th>
              <th className="px-4 py-3">Actual Date</th>
              <th className="px-4 py-3">Status</th>
              {!isCompletedGroup && <th className="px-4 py-3 text-right">Actions</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {!auctions.length ? (
              <tr>
                <td
                  colSpan={isCompletedGroup ? 4 : 5}
                  className="px-4 py-8 text-center text-slate-400"
                >
                  No auctions scheduled.
                </td>
              </tr>
            ) : (
              auctions.map((auction) => {
                const canReschedule =
                  !isCompletedGroup && auction.status === 'SCHEDULED'
                const canComplete =
                  isActiveGroup &&
                  auction.status === 'SCHEDULED' &&
                  activePeriod &&
                  auction.cycle_number === activePeriod.period_number

                return (
                  <tr key={auction.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-medium text-white">
                      {auction.cycle_number === 0
                        ? 'Cycle 0 (Initial)'
                        : `Cycle ${auction.cycle_number}`}
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {formatDate(auction.scheduled_auction_date)}
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {auction.actual_auction_date
                        ? formatDate(auction.actual_auction_date)
                        : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <ChitStatusBadge status={auction.status} />
                    </td>
                    {!isCompletedGroup && (
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          {canReschedule && (
                            <button
                              type="button"
                              onClick={() => {
                                setModalError('')
                                setRescheduleTarget(auction)
                                setNewScheduledDate(auction.scheduled_auction_date)
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-800"
                            >
                              <Calendar size={13} />
                              Reschedule
                            </button>
                          )}
                          {canComplete && (
                            <button
                              type="button"
                              onClick={() => {
                                setModalError('')
                                setCompleteTarget(auction)
                                setActualDate(auction.scheduled_auction_date)
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
                            >
                              <CheckCircle2 size={13} />
                              Complete
                            </button>
                          )}
                          {!canReschedule && !canComplete && (
                            <span className="text-xs text-slate-500">—</span>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <Modal
          title={`Reschedule Cycle ${rescheduleTarget.cycle_number}`}
          subtitle={`Current scheduled date: ${formatDate(rescheduleTarget.scheduled_auction_date)}`}
          onClose={() => setRescheduleTarget(null)}
        >
          <form onSubmit={handleReschedule} className="space-y-4">
            {modalError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {modalError}
              </div>
            )}
            <FormField label="New Scheduled Auction Date" required>
              <input
                type="date"
                value={newScheduledDate}
                onChange={(e) => setNewScheduledDate(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>
            <p className="text-xs text-slate-400">
              Proposed date: {formatDate(newScheduledDate)}
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
              >
                {submitting ? 'Saving...' : 'Confirm Reschedule'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Complete Auction Modal */}
      {completeTarget && (
        <Modal
          title={`Complete Auction Cycle ${completeTarget.cycle_number}`}
          subtitle={`Scheduled date: ${formatDate(completeTarget.scheduled_auction_date)}`}
          onClose={() => setCompleteTarget(null)}
        >
          <form onSubmit={handleComplete} className="space-y-4">
            {modalError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {modalError}
              </div>
            )}
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              Completing this auction closes Period {completeTarget.cycle_number} on the actual date and opens the next period starting the following day (unless this is the final cycle). Completed auctions cannot be undone.
            </div>
            <FormField label="Actual Auction Date" required>
              <input
                type="date"
                value={actualDate}
                onChange={(e) => setActualDate(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setCompleteTarget(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
              >
                {submitting ? 'Completing...' : 'Confirm Completion'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
