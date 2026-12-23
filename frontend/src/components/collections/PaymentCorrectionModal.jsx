import { useRef, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  PenLine,
  RefreshCw,
} from 'lucide-react'

import {
  convertPaymentToLeave,
  correctCollectionTransaction,
} from '../../api/collections'
import { FormField, Modal } from '../accounts/Modal'
import {
  formatAccountName,
  formatAmountForInput,
  formatINR,
  formatLongDate,
  getCollectionErrorMessage,
  getTodayDate,
  toPaise,
} from '../../utils/collections'

function getPaymentMethodLabel(method) {
  if (method === 'CASH') return 'Cash'
  if (method === 'UPI') return 'UPI'
  return method || '—'
}

function validateCorrectionReason(rawReason) {
  const trimmed = String(rawReason || '').trim()
  if (trimmed.length < 3) {
    return {
      valid: false,
      trimmed,
      error: 'Correction reason must contain at least 3 characters.',
    }
  }
  if (trimmed.length > 1000) {
    return {
      valid: false,
      trimmed,
      error: 'Correction reason must be 1000 characters or fewer.',
    }
  }
  return {
    valid: true,
    trimmed,
    error: '',
  }
}

export default function PaymentCorrectionModal({
  item,
  customerName,
  onSuccess,
  onClose,
}) {
  const todayDate = getTodayDate()
  const accountDisplayName = formatAccountName(
    customerName,
    item.account_number,
  )

  const [mode, setMode] = useState('PAYMENT')

  // Payment -> Payment fields
  const [amountInput, setAmountInput] = useState(() =>
    formatAmountForInput(item.amount),
  )
  const [paymentMethod, setPaymentMethod] = useState(
    item.payment_method || 'CASH',
  )
  const [collectionDate, setCollectionDate] = useState(
    item.collection_date || todayDate,
  )
  const [paymentReason, setPaymentReason] = useState('')
  const [leaveOverrideRequired, setLeaveOverrideRequired] = useState(false)
  const [confirmLeaveOverride, setConfirmLeaveOverride] = useState(false)

  // Payment -> Leave fields
  const [conversionReason, setConversionReason] = useState('')
  const [leaveReason, setLeaveReason] = useState('')
  const [confirmLeaveStep, setConfirmLeaveStep] = useState(false)

  // Shared UI states
  const [validationError, setValidationError] = useState('')
  const [apiError, setApiError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const submitLockRef = useRef(false)

  const leaveReasonCheck = validateCorrectionReason(conversionReason)
  const trimmedLeaveNote = leaveReason.trim()
  const leaveNoteTooLong = trimmedLeaveNote.length > 500
  const canProceedLeaveConversion =
    leaveReasonCheck.valid && !leaveNoteTooLong && !submitting

  function handleClose() {
    if (submitting) return
    onClose()
  }

  function handleModeSwitch(nextMode) {
    if (submitting || nextMode === mode) return
    setMode(nextMode)
    setConfirmLeaveStep(false)
    setValidationError('')
    setApiError('')
  }

  async function handleSubmitPaymentCorrection(event) {
    event.preventDefault()
    if (submitting || submitLockRef.current) return

    setValidationError('')
    setApiError('')

    const paise = toPaise(amountInput)
    if (paise === null || paise <= 0n) {
      setValidationError('Enter a valid positive payment amount.')
      return
    }

    if (!collectionDate) {
      setValidationError('Select a collection date.')
      return
    }

    if (collectionDate > todayDate) {
      setValidationError('Collection date cannot be in the future.')
      return
    }

    const reasonCheck = validateCorrectionReason(paymentReason)
    if (!reasonCheck.valid) {
      setValidationError(reasonCheck.error)
      return
    }

    if (leaveOverrideRequired && !confirmLeaveOverride) {
      setValidationError(
        'Confirm the Leave override checkbox below before saving.',
      )
      return
    }

    submitLockRef.current = true
    setSubmitting(true)

    try {
      const response = await correctCollectionTransaction(
        item.transaction_id,
        {
          amount: String(amountInput).trim(),
          payment_method: paymentMethod,
          collection_date: collectionDate,
          reason: reasonCheck.trimmed,
          confirm_leave_override: confirmLeaveOverride,
        },
      )

      onSuccess({
        mode: 'PAYMENT',
        item,
        response,
        affectedCollectionDate: collectionDate,
        newAmount: String(amountInput).trim(),
      })
    } catch (error) {
      const status = error?.response?.status
      const detail = error?.response?.data?.detail

      if (
        status === 409 &&
        typeof detail === 'string' &&
        detail.toUpperCase().includes('LEAVE')
      ) {
        setLeaveOverrideRequired(true)
      }

      if (status === 404) {
        setApiError(
          typeof detail === 'string' && detail
            ? detail
            : 'The selected payment was not found.',
        )
      } else {
        setApiError(
          getCollectionErrorMessage(
            error,
            'A server error occurred while updating the payment. Please try again.',
          ),
        )
      }
    } finally {
      submitLockRef.current = false
      setSubmitting(false)
    }
  }

  function handleOpenLeaveConfirmation(event) {
    event.preventDefault()
    if (submitting) return

    setValidationError('')
    setApiError('')

    if (!leaveReasonCheck.valid) {
      setValidationError(leaveReasonCheck.error)
      return
    }

    if (leaveNoteTooLong) {
      setValidationError('Leave reason must be 500 characters or fewer.')
      return
    }

    setConfirmLeaveStep(true)
  }

  async function handleConfirmConvertToLeave() {
    if (submitting || submitLockRef.current) return

    if (!leaveReasonCheck.valid || leaveNoteTooLong) {
      setConfirmLeaveStep(false)
      return
    }

    setValidationError('')
    setApiError('')
    submitLockRef.current = true
    setSubmitting(true)

    try {
      const response = await convertPaymentToLeave(item.transaction_id, {
        reason: leaveReasonCheck.trimmed,
        leave_reason: trimmedLeaveNote || null,
      })

      onSuccess({
        mode: 'LEAVE',
        item,
        response,
        affectedCollectionDate: item.collection_date,
      })
    } catch (error) {
      const status = error?.response?.status
      const detail = error?.response?.data?.detail

      if (status === 404) {
        setApiError(
          typeof detail === 'string' && detail
            ? detail
            : 'The selected payment was not found.',
        )
      } else {
        setApiError(
          getCollectionErrorMessage(
            error,
            'A server error occurred while converting the payment to Leave. Please try again.',
          ),
        )
      }
    } finally {
      submitLockRef.current = false
      setSubmitting(false)
    }
  }

  return (
    <Modal
      title={
        mode === 'LEAVE' && confirmLeaveStep
          ? 'Confirm Payment to Leave Conversion'
          : 'Correct Payment'
      }
      subtitle={`${accountDisplayName}${
        item.cycle_number !== null && item.cycle_number !== undefined
          ? ` · Cycle #${item.cycle_number}`
          : ''
      }`}
      onClose={handleClose}
      size="max-w-lg"
    >
      <div className="space-y-5">
        {/* Original Payment Summary */}
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <p className="text-xs text-slate-500">Customer</p>
              <p className="mt-0.5 font-medium text-white">
                {customerName || 'Unknown customer'}
              </p>
            </div>
            <div className="text-right">
              <p className="text-xs text-slate-500">Account</p>
              <p className="mt-0.5 font-medium text-slate-200">
                {accountDisplayName}
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Collection Date</p>
              <p className="mt-0.5 inline-flex items-center gap-1.5 font-medium text-slate-200">
                <CalendarDays size={13} className="text-emerald-400" />
                {formatLongDate(item.collection_date)}
              </p>
            </div>
            <div className="text-right">
              <p className="text-xs text-slate-500">Original Payment</p>
              <p className="mt-0.5 font-semibold text-emerald-300">
                {formatINR(item.amount)} ·{' '}
                {getPaymentMethodLabel(item.payment_method)}
              </p>
            </div>
          </div>
        </div>

        {/* Mode Switcher */}
        {!confirmLeaveStep && (
          <div
            role="tablist"
            aria-label="Correction operation"
            className="grid grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-slate-950/70 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'PAYMENT'}
              disabled={submitting}
              onClick={() => handleModeSwitch('PAYMENT')}
              className={`rounded-lg px-3 py-2 text-xs font-semibold transition ${
                mode === 'PAYMENT'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              } disabled:opacity-50`}
            >
              Correct Payment
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'LEAVE'}
              disabled={submitting}
              onClick={() => handleModeSwitch('LEAVE')}
              className={`rounded-lg px-3 py-2 text-xs font-semibold transition ${
                mode === 'LEAVE'
                  ? 'bg-amber-500 text-slate-950'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              } disabled:opacity-50`}
            >
              Convert Payment to Leave
            </button>
          </div>
        )}

        {(validationError || apiError) && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-3 text-xs text-rose-200"
          >
            <AlertCircle size={16} className="mt-0.5 shrink-0 text-rose-400" />
            <span>{apiError || validationError}</span>
          </div>
        )}

        {/* Mode 1: Payment -> Payment */}
        {mode === 'PAYMENT' && (
          <form onSubmit={handleSubmitPaymentCorrection} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label="New Amount (₹)" required>
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  value={amountInput}
                  disabled={submitting}
                  onChange={(event) => {
                    setAmountInput(event.target.value)
                    if (validationError) setValidationError('')
                    if (apiError) setApiError('')
                  }}
                  className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none disabled:opacity-50"
                />
              </FormField>

              <FormField label="Payment Method" required>
                <select
                  value={paymentMethod}
                  disabled={submitting}
                  onChange={(event) => {
                    setPaymentMethod(event.target.value)
                    if (apiError) setApiError('')
                  }}
                  className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none disabled:opacity-50"
                >
                  <option value="CASH">Cash</option>
                  <option value="UPI">UPI</option>
                </select>
              </FormField>
            </div>

            <FormField label="Collection Date" required>
              <input
                type="date"
                max={todayDate}
                value={collectionDate}
                disabled={submitting}
                onChange={(event) => {
                  setCollectionDate(event.target.value)
                  setLeaveOverrideRequired(false)
                  setConfirmLeaveOverride(false)
                  if (validationError) setValidationError('')
                  if (apiError) setApiError('')
                }}
                className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none disabled:opacity-50"
              />
            </FormField>

            <FormField
              label="Correction Reason"
              required
              hint="Required (3 to 1000 characters)."
            >
              <textarea
                rows={3}
                maxLength={1000}
                value={paymentReason}
                disabled={submitting}
                onChange={(event) => {
                  setPaymentReason(event.target.value)
                  if (validationError) setValidationError('')
                  if (apiError) setApiError('')
                }}
                placeholder="e.g. Entered ₹1,000 instead of ₹1,500"
                className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none disabled:opacity-50"
              />
            </FormField>

            {leaveOverrideRequired && (
              <label className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmLeaveOverride}
                  disabled={submitting}
                  onChange={(event) => {
                    setConfirmLeaveOverride(event.target.checked)
                    if (validationError) setValidationError('')
                    if (apiError) setApiError('')
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-amber-500/50 bg-slate-900 text-amber-500 focus:ring-amber-500"
                />
                <span>
                  The selected collection date is currently marked as Leave.
                  Confirm to override that Leave with this corrected payment.
                </span>
              </label>
            )}

            <div className="flex items-center justify-end gap-3 border-t border-slate-800 pt-4">
              <button
                type="button"
                disabled={submitting}
                onClick={handleClose}
                className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? (
                  <>
                    <RefreshCw size={15} className="animate-spin" />
                    Saving Correction...
                  </>
                ) : (
                  <>
                    <PenLine size={15} />
                    Save Correction
                  </>
                )}
              </button>
            </div>
          </form>
        )}

        {/* Mode 2 Step 1: Payment -> Leave Form */}
        {mode === 'LEAVE' && !confirmLeaveStep && (
          <form onSubmit={handleOpenLeaveConfirmation} className="space-y-4">
            <div className="rounded-xl border border-amber-500/25 bg-amber-500/10 p-3.5 text-xs leading-relaxed text-amber-200">
              Converting this payment into Leave keeps the original payment in
              history as superseded, removes it from total collected, and marks{' '}
              <span className="font-semibold text-white">
                {formatLongDate(item.collection_date)}
              </span>{' '}
              as Leave.
            </div>

            <FormField
              label="Correction Reason"
              required
              hint={`${leaveReasonCheck.trimmed.length}/1000 characters (minimum 3 required).`}
              error={
                conversionReason.length > 0 && !leaveReasonCheck.valid
                  ? leaveReasonCheck.error
                  : ''
              }
            >
              <textarea
                rows={3}
                maxLength={1000}
                value={conversionReason}
                disabled={submitting}
                onChange={(event) => {
                  setConversionReason(event.target.value)
                  if (validationError) setValidationError('')
                  if (apiError) setApiError('')
                }}
                placeholder="e.g. Payment recorded by mistake; customer was on leave"
                className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none disabled:opacity-50"
              />
            </FormField>

            <FormField
              label="Leave Reason (optional)"
              hint={`${trimmedLeaveNote.length}/500 characters.`}
              error={
                leaveNoteTooLong
                  ? 'Leave reason must be 500 characters or fewer.'
                  : ''
              }
            >
              <textarea
                rows={2}
                maxLength={500}
                value={leaveReason}
                disabled={submitting}
                onChange={(event) => {
                  setLeaveReason(event.target.value)
                  if (validationError) setValidationError('')
                  if (apiError) setApiError('')
                }}
                placeholder="e.g. Shop closed, customer out of town"
                className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none disabled:opacity-50"
              />
            </FormField>

            <div className="flex items-center justify-end gap-3 border-t border-slate-800 pt-4">
              <button
                type="button"
                disabled={submitting}
                onClick={handleClose}
                className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!canProceedLeaveConversion}
                className="rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Review Conversion
              </button>
            </div>
          </form>
        )}

        {/* Mode 2 Step 2: Payment -> Leave Confirmation Dialog */}
        {mode === 'LEAVE' && confirmLeaveStep && (
          <div className="space-y-4">
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-2.5">
              <div className="flex items-start gap-2.5">
                <AlertTriangle
                  size={18}
                  className="mt-0.5 shrink-0 text-amber-400"
                />
                <div className="space-y-2 text-xs leading-relaxed text-amber-100">
                  <p className="font-semibold text-white">
                    Are you sure you want to convert this payment into Leave?
                  </p>
                  <p>
                    The original payment will remain in the transaction history,
                    but it will no longer count towards the amount collected.
                    The collection date will be marked as Leave.
                  </p>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Customer</span>
                <span className="font-medium text-white">
                  {customerName || 'Unknown customer'}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Account Number</span>
                <span className="font-medium text-slate-200">
                  {accountDisplayName}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Collection Date</span>
                <span className="font-medium text-slate-200">
                  {formatLongDate(item.collection_date)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Original Payment</span>
                <span className="font-semibold text-white">
                  {formatINR(item.amount)} (
                  {getPaymentMethodLabel(item.payment_method)})
                </span>
              </div>
              <div className="border-t border-slate-800/80 pt-2">
                <p className="text-slate-400">Correction Reason</p>
                <p className="mt-0.5 text-slate-200">
                  {leaveReasonCheck.trimmed}
                </p>
              </div>
              {trimmedLeaveNote && (
                <div>
                  <p className="text-slate-400">Leave Reason</p>
                  <p className="mt-0.5 text-slate-200">{trimmedLeaveNote}</p>
                </div>
              )}
            </div>

            <div className="flex items-center justify-end gap-3 border-t border-slate-800 pt-4">
              <button
                type="button"
                disabled={submitting}
                onClick={() => {
                  setConfirmLeaveStep(false)
                  if (apiError) setApiError('')
                }}
                className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleConfirmConvertToLeave}
                className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? (
                  <>
                    <RefreshCw size={15} className="animate-spin" />
                    Converting...
                  </>
                ) : (
                  <>
                    <CheckCircle2 size={15} />
                    Confirm Conversion
                  </>
                )}
              </button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  )
}
