import { useMemo, useState } from 'react'
import { Edit3, Lock, Search, Trash2, UserPlus } from 'lucide-react'
import { FormField, Modal } from '../accounts/Modal'
import {
  addParticipantToGroup,
  removeParticipantFromGroup,
  updateChitAccountNotes,
} from '../../api/chit'
import { getCustomers } from '../../api/customers'
import { getErrorMessage } from '../../utils/reports'

export default function ChitParticipantsPanel({
  groupDetail,
  onMutated,
  onFeedback,
}) {
  const isDraft = groupDetail.status === 'DRAFT'
  const participants = useMemo(
    () => groupDetail.participants || [],
    [groupDetail.participants]
  )
  const existingCustomerIds = useMemo(
    () => new Set(participants.map((p) => p.customer_id)),
    [participants]
  )

  // Add participant modal
  const [showAddModal, setShowAddModal] = useState(false)
  const [customers, setCustomers] = useState([])
  const [loadingCustomers, setLoadingCustomers] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCustomerId, setSelectedCustomerId] = useState('')
  const [newNotes, setNewNotes] = useState('')
  const [submittingAdd, setSubmittingAdd] = useState(false)
  const [modalError, setModalError] = useState('')

  // Remove confirmation modal
  const [removeTarget, setRemoveTarget] = useState(null)
  const [submittingRemove, setSubmittingRemove] = useState(false)

  // Notes edit modal
  const [notesTarget, setNotesTarget] = useState(null)
  const [notesDraft, setNotesDraft] = useState('')
  const [submittingNotes, setSubmittingNotes] = useState(false)

  const openAddModal = async () => {
    setModalError('')
    setSearchQuery('')
    setSelectedCustomerId('')
    setNewNotes('')
    setShowAddModal(true)
    setLoadingCustomers(true)
    try {
      const data = await getCustomers()
      setCustomers(Array.isArray(data) ? data : [])
    } catch (err) {
      setModalError(getErrorMessage(err, 'Unable to load customers right now.'))
    } finally {
      setLoadingCustomers(false)
    }
  }

  const eligibleCustomers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return customers.filter((c) => {
      if (c.status !== 'ACTIVE') return false
      if (existingCustomerIds.has(c.id)) return false
      if (!q) return true
      return (
        String(c.full_name || '').toLowerCase().includes(q) ||
        String(c.mobile_number || '').toLowerCase().includes(q)
      )
    })
  }, [customers, existingCustomerIds, searchQuery])

  const handleAddParticipant = async (e) => {
    e.preventDefault()
    setModalError('')
    if (!selectedCustomerId) {
      setModalError('Please select a customer to add.')
      return
    }
    setSubmittingAdd(true)
    try {
      const added = await addParticipantToGroup(groupDetail.id, {
        customer_id: selectedCustomerId,
        notes: newNotes.trim() || null,
      })
      setShowAddModal(false)
      onFeedback('success', `${added.display_name} added to group.`)
      await onMutated()
    } catch (err) {
      setModalError(getErrorMessage(err, 'Could not add participant.'))
    } finally {
      setSubmittingAdd(false)
    }
  }

  const handleConfirmRemove = async () => {
    if (!removeTarget) return
    setModalError('')
    setSubmittingRemove(true)
    try {
      await removeParticipantFromGroup(groupDetail.id, removeTarget.customer_id)
      const label = removeTarget.display_name
      setRemoveTarget(null)
      onFeedback('success', `${label} removed from group.`)
      await onMutated()
    } catch (err) {
      setModalError(getErrorMessage(err, 'Could not remove participant.'))
    } finally {
      setSubmittingRemove(false)
    }
  }

  const handleSaveNotes = async (e) => {
    e.preventDefault()
    if (!notesTarget) return
    setModalError('')
    setSubmittingNotes(true)
    try {
      await updateChitAccountNotes(notesTarget.id, notesDraft.trim() || null)
      const label = notesTarget.display_name
      setNotesTarget(null)
      onFeedback('success', `Notes updated for ${label}.`)
      await onMutated()
    } catch (err) {
      setModalError(getErrorMessage(err, 'Could not update notes.'))
    } finally {
      setSubmittingNotes(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2.5 text-sm text-slate-300">
          {!isDraft && <Lock size={15} className="text-slate-400" />}
          <span>
            {isDraft
              ? 'Add or remove existing active customers before activating this group.'
              : 'Membership is permanently locked. Notes remain editable.'}
          </span>
        </div>

        {isDraft && (
          <button
            type="button"
            onClick={openAddModal}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
          >
            <UserPlus size={16} />
            Add Participant
          </button>
        )}
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Chit Account</th>
              <th className="px-4 py-3">Mobile</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Notes</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {!participants.length ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                  {isDraft
                    ? 'No participants added yet. Click Add Participant to select existing customers.'
                    : 'No participants recorded in this group.'}
                </td>
              </tr>
            ) : (
              participants.map((p) => (
                <tr key={p.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-medium text-white">
                    {p.display_name}
                  </td>
                  <td className="px-4 py-3 text-slate-300">{p.mobile_number}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                      {p.status}
                    </span>
                  </td>
                  <td className="max-w-xs truncate px-4 py-3 text-slate-400">
                    {p.notes || '—'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setModalError('')
                          setNotesTarget(p)
                          setNotesDraft(p.notes || '')
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
                      >
                        <Edit3 size={13} />
                        Notes
                      </button>

                      {isDraft && (
                        <button
                          type="button"
                          onClick={() => {
                            setModalError('')
                            setRemoveTarget(p)
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
                        >
                          <Trash2 size={13} />
                          Remove
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Add Participant Modal */}
      {showAddModal && (
        <Modal
          title="Add Participant"
          subtitle={`Select an existing active customer to join #${groupDetail.group_code}.`}
          onClose={() => setShowAddModal(false)}
        >
          <form onSubmit={handleAddParticipant} className="space-y-4">
            {modalError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {modalError}
              </div>
            )}

            <FormField label="Search Customer">
              <div className="relative">
                <Search
                  size={15}
                  className="pointer-events-none absolute left-3 top-3 text-slate-500"
                />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by name or mobile number"
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-9 pr-3 text-sm text-white focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </FormField>

            <FormField label="Customer" required>
              {loadingCustomers ? (
                <p className="text-sm text-slate-400">Loading customers...</p>
              ) : (
                <select
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  required
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                >
                  <option value="">Select customer ({eligibleCustomers.length} available)</option>
                  {eligibleCustomers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.full_name} — {c.mobile_number}
                    </option>
                  ))}
                </select>
              )}
            </FormField>

            <FormField label="Notes (Optional)">
              <input
                type="text"
                maxLength={1000}
                value={newNotes}
                onChange={(e) => setNewNotes(e.target.value)}
                placeholder="Optional note for this chit account"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submittingAdd || !selectedCustomerId}
                className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
              >
                {submittingAdd ? 'Adding...' : 'Add Participant'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Remove Confirmation Modal */}
      {removeTarget && (
        <Modal
          title="Remove Participant"
          subtitle={`Remove ${removeTarget.display_name} from #${groupDetail.group_code}?`}
          onClose={() => setRemoveTarget(null)}
        >
          <div className="space-y-4">
            {modalError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {modalError}
              </div>
            )}
            <p className="text-sm text-slate-300">
              This removes the participant from this DRAFT group. The backend will block removal if any historical chit records exist.
            </p>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setRemoveTarget(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submittingRemove}
                onClick={handleConfirmRemove}
                className="rounded-xl bg-rose-500 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-400 disabled:opacity-60"
              >
                {submittingRemove ? 'Removing...' : 'Confirm Remove'}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Edit Notes Modal */}
      {notesTarget && (
        <Modal
          title="Update Account Notes"
          subtitle={notesTarget.display_name}
          onClose={() => setNotesTarget(null)}
        >
          <form onSubmit={handleSaveNotes} className="space-y-4">
            {modalError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {modalError}
              </div>
            )}
            <FormField label="Notes">
              <textarea
                rows={4}
                maxLength={1000}
                value={notesDraft}
                onChange={(e) => setNotesDraft(e.target.value)}
                placeholder="Optional operational notes for this chit account"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </FormField>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setNotesTarget(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submittingNotes}
                className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
              >
                {submittingNotes ? 'Saving...' : 'Save Notes'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
