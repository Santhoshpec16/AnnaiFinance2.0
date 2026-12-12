import { useMemo, useState } from 'react'
import { AlertCircle, ChevronDown, LoaderCircle } from 'lucide-react'

import { createAccount } from '../../api/accounts'
import {
  calculateLoanPreview,
  extract422FieldErrors,
  formatINR,
  getErrorMessage,
  getTodayDate,
  validateAccountCreateForm,
} from '../../utils/accounts'
import { FormField, Modal } from './Modal'

const createInitialFormState = () => ({
  customer_id: '',
  assignment_method: 'AUTO',
  account_number: '',
  notes: '',
  loan: {
    principal_amount: '',
    duration_days: '',
    interest_rate: '',
    disbursement_date: getTodayDate(),
    disbursement_method: '',
  },
})

export default function AccountCreateModal({ customers, onClose, onCreated }) {
  const [form, setForm] = useState(createInitialFormState)
  const [fieldErrors, setFieldErrors] = useState({})
  const [submitting, setSubmitting] = useState(false)
  const [apiError, setApiError] = useState('')

  const eligibleCustomers = useMemo(
    () => customers.filter((customer) => customer.status === 'ACTIVE'),
    [customers],
  )

  const preview = useMemo(
    () =>
      calculateLoanPreview(
        form.loan.principal_amount,
        form.loan.duration_days,
        form.loan.interest_rate,
      ),
    [
      form.loan.principal_amount,
      form.loan.duration_days,
      form.loan.interest_rate,
    ],
  )

  const clearFieldError = (name) => {
    setApiError('')
    setFieldErrors((previous) => {
      if (!previous[name]) return previous
      const next = { ...previous }
      delete next[name]
      return next
    })
  }

  const handleChange = (event) => {
    const { name, value } = event.target

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }))

    clearFieldError(name)
  }

  const handleLoanChange = (event) => {
    const { name, value } = event.target

    setForm((previous) => ({
      ...previous,
      loan: {
        ...previous.loan,
        [name]: value,
      },
    }))

    clearFieldError(name)
  }

  const handleAssignmentMethodChange = (method) => {
    setForm((previous) => ({
      ...previous,
      assignment_method: method,
      account_number: '',
    }))

    clearFieldError('account_number')
  }

  const handleFieldBlur = (fieldName) => {
    const { fieldErrors: latestErrors } = validateAccountCreateForm(
      form,
      eligibleCustomers,
    )

    setFieldErrors((previous) => {
      const next = { ...previous }
      if (latestErrors[fieldName]) {
        next[fieldName] = latestErrors[fieldName]
      } else {
        delete next[fieldName]
      }
      return next
    })
  }

  const visibleFieldError = (fieldName) => fieldErrors[fieldName]

  const getInputBorderClass = (fieldName) =>
    visibleFieldError(fieldName)
      ? 'border-rose-500/70 focus:border-rose-400'
      : 'border-slate-700 focus:border-emerald-500'

  const handleSubmit = async (event) => {
    event.preventDefault()

    if (submitting) {
      return
    }

    setApiError('')

    const validation = validateAccountCreateForm(form, eligibleCustomers)

    if (!validation.isValid) {
      setFieldErrors(validation.fieldErrors)
      return
    }

    setFieldErrors({})

    const payload = {
      customer_id: form.customer_id,
      assignment_method: form.assignment_method,
      account_number:
        form.assignment_method === 'MANUAL'
          ? validation.parsedAccountNumber
          : null,
      notes: form.notes.trim() || null,
      initial_loan: {
        principal_amount: validation.preview.principal,
        duration_days: validation.preview.duration,
        interest_rate: validation.preview.interestRate,
        disbursement_date: form.loan.disbursement_date,
        disbursement_method: form.loan.disbursement_method || null,
      },
    }

    let createdAccount

    try {
      setSubmitting(true)
      createdAccount = await createAccount(payload)
    } catch (requestError) {
      const message = getErrorMessage(requestError)
      const serverFieldErrors = extract422FieldErrors(requestError)

      if (
        requestError?.response?.status === 409 &&
        form.assignment_method === 'MANUAL' &&
        /account number/i.test(message)
      ) {
        serverFieldErrors.account_number = message
      }

      if (Object.keys(serverFieldErrors).length > 0) {
        setFieldErrors((previous) => ({ ...previous, ...serverFieldErrors }))
      }

      setApiError(message)
      setSubmitting(false)
      return
    }

    setForm(createInitialFormState())
    setFieldErrors({})
    setSubmitting(false)
    onClose()

    if (onCreated) {
      await onCreated(createdAccount)
    }
  }

  return (
    <Modal
      title="Create account"
      subtitle="Create a permanent account and its initial loan cycle."
      onClose={() => {
        if (!submitting) onClose()
      }}
      size="max-w-2xl"
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-6">
        {apiError && (
          <div className="flex gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-300">
            <AlertCircle size={18} className="mt-0.5 shrink-0" />
            <span>{apiError}</span>
          </div>
        )}

        {/* Customer */}
        <FormField
          label="Customer"
          required
          error={visibleFieldError('customer_id')}
          hint={
            eligibleCustomers.length === 0
              ? 'Only ACTIVE customers can open an account.'
              : undefined
          }
        >
          <div className="relative">
            <select
              name="customer_id"
              value={form.customer_id}
              onChange={handleChange}
              onBlur={() => handleFieldBlur('customer_id')}
              disabled={submitting}
              className={`w-full appearance-none rounded-xl border bg-slate-950 px-4 py-3 pr-10 text-sm text-white outline-none transition disabled:opacity-60 ${getInputBorderClass('customer_id')}`}
            >
              <option value="">Select an active customer</option>

              {eligibleCustomers.map((customer) => (
                <option key={customer.id} value={customer.id}>
                  {customer.full_name} — {customer.mobile_number}
                </option>
              ))}
            </select>

            <ChevronDown
              size={17}
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
            />
          </div>

          {eligibleCustomers.length === 0 && (
            <p className="mt-2 text-xs text-amber-400">
              No active customers available. Register or activate a customer first.
            </p>
          )}
        </FormField>

        {/* Account number assignment */}
        <FormField label="Account number assignment" required>
          <div className="grid grid-cols-2 gap-3">
            {['AUTO', 'MANUAL'].map((method) => {
              const selected = form.assignment_method === method

              return (
                <button
                  key={method}
                  type="button"
                  disabled={submitting}
                  onClick={() => handleAssignmentMethodChange(method)}
                  className={`rounded-xl border p-3 text-left transition disabled:opacity-60 ${
                    selected
                      ? 'border-emerald-500 bg-emerald-500/10 text-emerald-300'
                      : 'border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600'
                  }`}
                >
                  <p className="text-sm font-semibold">
                    {method === 'AUTO' ? 'Automatic' : 'Manual'}
                  </p>
                  <p className="mt-1 text-xs opacity-70">
                    {method === 'AUTO'
                      ? 'Assign smallest available number'
                      : 'Enter custom account number'}
                  </p>
                </button>
              )
            })}
          </div>
        </FormField>

        {form.assignment_method === 'MANUAL' && (
          <FormField
            label="Account number"
            required
            error={visibleFieldError('account_number')}
            hint="Must be a positive whole number unused by any active account of this customer."
          >
            <input
              type="number"
              name="account_number"
              min="1"
              step="1"
              value={form.account_number}
              onChange={handleChange}
              onBlur={() => handleFieldBlur('account_number')}
              disabled={submitting}
              placeholder="e.g. 1"
              className={`w-full rounded-xl border bg-slate-950 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${getInputBorderClass('account_number')}`}
            />
          </FormField>
        )}

        {/* Initial loan */}
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div>
            <h3 className="font-semibold text-white">Initial loan details</h3>
            <p className="mt-1 text-xs text-slate-500">
              These terms create immutable Loan Cycle 1 for this account.
            </p>
          </div>

          <FormField
            label="Principal amount (₹)"
            required
            hint="Minimum ₹10,000. Must be a multiple of ₹1,000."
            error={visibleFieldError('principal_amount')}
          >
            <input
              type="number"
              name="principal_amount"
              min="10000"
              max="9999999999.99"
              step="1000"
              value={form.loan.principal_amount}
              onChange={handleLoanChange}
              onBlur={() => handleFieldBlur('principal_amount')}
              disabled={submitting}
              placeholder="e.g. 100000"
              className={`w-full rounded-xl border bg-slate-900 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${getInputBorderClass('principal_amount')}`}
            />
          </FormField>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField
              label="Duration (days)"
              required
              hint="Common durations: 50 or 100 days."
              error={visibleFieldError('duration_days')}
            >
              <input
                type="number"
                name="duration_days"
                min="1"
                step="1"
                value={form.loan.duration_days}
                onChange={handleLoanChange}
                onBlur={() => handleFieldBlur('duration_days')}
                disabled={submitting}
                placeholder="e.g. 100"
                className={`w-full rounded-xl border bg-slate-900 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${getInputBorderClass('duration_days')}`}
              />
            </FormField>

            <FormField
              label="Interest rate (%)"
              required
              hint="Whole number between 0 and 100."
              error={visibleFieldError('interest_rate')}
            >
              <input
                type="number"
                name="interest_rate"
                min="0"
                max="100"
                step="1"
                value={form.loan.interest_rate}
                onChange={handleLoanChange}
                onBlur={() => handleFieldBlur('interest_rate')}
                disabled={submitting}
                placeholder="e.g. 10"
                className={`w-full rounded-xl border bg-slate-900 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${getInputBorderClass('interest_rate')}`}
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField
              label="Disbursement date"
              required
              hint="Actual handover date (today or earlier)."
              error={visibleFieldError('disbursement_date')}
            >
              <input
                type="date"
                name="disbursement_date"
                value={form.loan.disbursement_date}
                max={getTodayDate()}
                onChange={handleLoanChange}
                onBlur={() => handleFieldBlur('disbursement_date')}
                disabled={submitting}
                className={`w-full rounded-xl border bg-slate-900 px-4 py-3 text-sm text-white outline-none transition disabled:opacity-60 ${getInputBorderClass('disbursement_date')}`}
              />
            </FormField>

            <FormField
              label="Disbursement method"
              hint="Optional (CASH or UPI)"
              error={visibleFieldError('disbursement_method')}
            >
              <select
                name="disbursement_method"
                value={form.loan.disbursement_method}
                onChange={handleLoanChange}
                disabled={submitting}
                className={`w-full rounded-xl border bg-slate-900 px-4 py-3 text-sm text-white outline-none transition disabled:opacity-60 ${getInputBorderClass('disbursement_method')}`}
              >
                <option value="">Not specified</option>
                <option value="CASH">CASH</option>
                <option value="UPI">UPI</option>
              </select>
            </FormField>
          </div>

          {/* Live calculation preview */}
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
            <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Loan calculation preview
            </p>

            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-slate-500">Principal</p>
                <p className="mt-1 font-semibold text-white">
                  {preview.principal !== null ? formatINR(preview.principal) : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Upfront interest</p>
                <p className="mt-1 font-semibold text-amber-400">
                  {preview.upfrontInterest !== null
                    ? formatINR(preview.upfrontInterest)
                    : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Net handover</p>
                <p className="mt-1 font-semibold text-white">
                  {preview.netHandover !== null
                    ? formatINR(preview.netHandover)
                    : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Daily collection</p>
                <p className="mt-1 font-bold text-emerald-400">
                  {preview.validDailyCollection
                    ? formatINR(preview.dailyCollection)
                    : '—'}
                </p>
              </div>
            </div>

            {preview.validPrincipal &&
              preview.validDuration &&
              !preview.validDailyCollection && (
                <p className="mt-3 text-xs text-rose-400">
                  Principal must divide evenly by duration for a whole-number daily collection.
                </p>
              )}
          </div>
        </div>

        {/* Notes */}
        <FormField
          label="Account notes"
          error={visibleFieldError('notes')}
        >
          <textarea
            name="notes"
            value={form.notes}
            onChange={handleChange}
            onBlur={() => handleFieldBlur('notes')}
            rows={3}
            maxLength={1000}
            disabled={submitting}
            placeholder="Optional account notes..."
            className={`w-full resize-none rounded-xl border bg-slate-950 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${getInputBorderClass('notes')}`}
          />
        </FormField>

        {/* Actions */}
        <div className="flex justify-end gap-3 border-t border-slate-800 pt-5">
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 transition hover:bg-slate-800 disabled:opacity-50"
          >
            Cancel
          </button>

          <button
            type="submit"
            disabled={submitting || eligibleCustomers.length === 0}
            className="flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting && (
              <LoaderCircle size={16} className="animate-spin" />
            )}
            {submitting ? 'Creating account...' : 'Create account'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
