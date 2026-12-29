import { useState } from 'react'
import { FormField, Modal } from '../accounts/Modal'
import { createChitGroup, updateChitGroup } from '../../api/chit'
import { getErrorMessage, getTodayDate } from '../../utils/reports'

export default function ChitGroupFormModal({
  mode = 'create',
  group = null,
  onClose,
  onSaved,
}) {
  const isEdit = mode === 'edit' && Boolean(group)

  const [groupCode, setGroupCode] = useState(isEdit ? group.group_code : '')
  const [groupName, setGroupName] = useState(isEdit ? group.group_name : '')
  const [firstAuctionDate, setFirstAuctionDate] = useState(
    isEdit ? group.first_auction_date : getTodayDate()
  )
  const [durationMonths, setDurationMonths] = useState(
    isEdit ? String(group.duration_months) : '10'
  )
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')

    const code = groupCode.trim().toUpperCase()
    const name = groupName.trim()
    if (!code) {
      setError('Group code is required.')
      return
    }
    if (!name) {
      setError('Group name is required.')
      return
    }

    setSubmitting(true)
    try {
      let saved
      if (isEdit) {
        const payload = {}
        if (code !== group.group_code) payload.group_code = code
        if (name !== group.group_name) payload.group_name = name
        if (Object.keys(payload).length === 0) {
          onClose()
          return
        }
        saved = await updateChitGroup(group.id, payload)
      } else {
        const dur = Number(durationMonths)
        if (!Number.isInteger(dur) || dur < 1 || dur > 120) {
          setError('Duration must be a whole number between 1 and 120 months.')
          setSubmitting(false)
          return
        }
        saved = await createChitGroup({
          group_code: code,
          group_name: name,
          first_auction_date: firstAuctionDate,
          duration_months: dur,
        })
      }
      onSaved(saved)
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save chit group.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      title={isEdit ? `Edit Group #${group.group_code}` : 'Create Chit Group'}
      subtitle={
        isEdit
          ? 'Update group code or name while the group is in DRAFT status.'
          : 'The backend will automatically generate the auction schedule.'
      }
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            {error}
          </div>
        )}

        <FormField label="Group Code" required hint="Short unique code, e.g. G10">
          <input
            type="text"
            maxLength={30}
            value={groupCode}
            onChange={(e) => setGroupCode(e.target.value)}
            placeholder="e.g. G10"
            required
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm uppercase text-white focus:border-emerald-500 focus:outline-none"
          />
        </FormField>

        <FormField label="Group Name" required>
          <input
            type="text"
            maxLength={150}
            value={groupName}
            onChange={(e) => setGroupName(e.target.value)}
            placeholder="e.g. Monthly 10th Chit"
            required
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
          />
        </FormField>

        {!isEdit && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField label="First Auction Date" required>
              <input
                type="date"
                value={firstAuctionDate}
                onChange={(e) => setFirstAuctionDate(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>

            <FormField label="Duration (Months)" required hint="Default is 10 months">
              <input
                type="number"
                min={1}
                max={120}
                step={1}
                value={durationMonths}
                onChange={(e) => setDurationMonths(e.target.value)}
                required
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>
          </div>
        )}

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? 'Saving...' : isEdit ? 'Save Changes' : 'Create Group'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
