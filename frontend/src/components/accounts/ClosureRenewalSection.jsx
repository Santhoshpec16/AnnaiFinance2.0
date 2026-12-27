import { useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  LoaderCircle,
  Lock,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'

import { closeOrRenewAccount, verifyAccountClosure } from '../../api/accounts'
import {
  formatDate,
  formatINR,
  formatReferenceNumber,
  getErrorMessage,
  getTodayDate,
  validateRenewalForm,
} from '../../utils/accounts'

export default function ClosureRenewalSection({
  account,
  onCompleted,
}) {
  const [verifying, setVerifying] = useState(false)
  const [verification, setVerification] = useState(null)
  const [verifyError, setVerifyError] = useState('')
  const [selectedAction, setSelectedAction] = useState(null)

  const [closureNotes, setClosureNotes] = useState('')
  const [confirmingClosure, setConfirmingClosure] = useState(false)

  const [renewalForm, setRenewalForm] = useState(() => ({
    disbursement_date: getTodayDate(),
    disbursement_method: '',
    notes: '',
  }))
  const [renewalFieldErrors, setRenewalFieldErrors] = useState({})
  const [confirmingRenewal, setConfirmingRenewal] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState('')

  if (!account || account.status !== 'ACTIVE') {
    return null
  }

  const handleVerify = async () => {
    if (verifying || submitting) return

    setVerifying(true)
    setVerifyError('')
    setSelectedAction(null)
    setConfirmingClosure(false)
    setConfirmingRenewal(false)
    setRenewalFieldErrors({})
    setSubmitError('')

    try {
      const response = await verifyAccountClosure(account.id)
      setVerification(response)
    } catch (requestError) {
      setVerification(null)
      setVerifyError(getErrorMessage(requestError))
    } finally {
      setVerifying(false)
    }
  }

  const handleRenewalReview = (event) => {
    event.preventDefault()
    if (submitting) return

    setSubmitError('')
    const validation = validateRenewalForm(renewalForm)

    if (!validation.isValid) {
      setRenewalFieldErrors(validation.fieldErrors)
      return
    }

    setRenewalFieldErrors({})
    setConfirmingRenewal(true)
  }

  const handleRenewalConfirm = async () => {
    if (submitting) return

    setSubmitError('')
    const validation = validateRenewalForm(renewalForm)

    if (!validation.isValid) {
      setRenewalFieldErrors(validation.fieldErrors)
      setConfirmingRenewal(false)
      return
    }

    let response

    try {
      setSubmitting(true)

     response = await closeOrRenewAccount(account.id, {
        closure_type: 'RENEWED',
        notes: renewalForm.notes.trim() || null,
        renewal_data: {
          disbursement_date: renewalForm.disbursement_date,
          disbursement_method: renewalForm.disbursement_method || null,
        },
      })
    } catch (requestError) {
      setSubmitError(getErrorMessage(requestError))
      setSubmitting(false)
      return
    }

    setVerification(null)
    setSelectedAction(null)
    setConfirmingRenewal(false)
    setRenewalFieldErrors({})
    setRenewalForm({
      disbursement_date: getTodayDate(),
      disbursement_method: '',
      notes: '',
    })
    setSubmitting(false)

    const newCycleLabel = response?.new_cycle_number
      ? `Loan #${response.new_cycle_number}`
      : 'New loan'

    const formattedRef = formatReferenceNumber(
      response?.reference_year,
      response?.reference_number,
    )
    const refSuffix = formattedRef !== '—' ? ` Reference No: ${formattedRef}.` : ''

    await onCompleted({
      response,
      message: `${newCycleLabel} created and previous cycle renewed successfully.${refSuffix}`,
    })
  }

  const handlePermanentClosureConfirm = async () => {
    if (submitting) return

    setSubmitError('')

    let response

    try {
      setSubmitting(true)

      response = await closeOrRenewAccount(account.id, {
        closure_type: 'COMPLETELY_CLOSED',
        notes: closureNotes.trim() || null,
      })
    } catch (requestError) {
      setSubmitError(getErrorMessage(requestError))
      setSubmitting(false)
      return
    }

    setVerification(null)
    setSelectedAction(null)
    setClosureNotes('')
    setConfirmingClosure(false)
    setSubmitting(false)

    await onCompleted({
      response,
      message: `Account #${account.account_number} has been permanently closed.`,
    })
  }

  const availableActions = Array.isArray(verification?.available_actions)
    ? verification.available_actions
    : []

  const isEligible = Boolean(
    verification?.eligible_for_closure && availableActions.length > 0,
  )

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <ShieldCheck size={14} className="text-emerald-400" />
            Closure &amp; renewal eligibility
          </h4>
          <p className="mt-1 text-xs text-slate-500">
            Check remaining balance before closing or renewing this account.
          </p>
        </div>

        <button
          type="button"
          onClick={handleVerify}
          disabled={verifying}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {verifying ? (
            <LoaderCircle size={14} className="animate-spin" />
          ) : (
            <RefreshCw size={14} />
          )}
          {verifying
            ? 'Verifying...'
            : verification
              ? 'Re-verify closure'
              : 'Verify closure'}
        </button>
      </div>

      {verifyError && (
        <div className="flex gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <span>{verifyError}</span>
        </div>
      )}

      {verification && (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {isEligible ? (
                <CheckCircle2 size={17} className="text-emerald-400" />
              ) : (
                <Lock size={17} className="text-amber-400" />
              )}
              <span className="text-sm font-semibold text-white">
                Cycle #{verification.cycle_number} Verification
              </span>
            </div>

            <span
              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                isEligible
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                  : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
              }`}
            >
              {isEligible ? 'Eligible' : 'Not eligible'}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-slate-500">Current cycle</p>
              <p className="mt-1 font-semibold text-white">
                Cycle #{verification.cycle_number} ({verification.loan_cycle_status})
              </p>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-slate-500">Principal</p>
              <p className="mt-1 font-semibold text-white">
                {formatINR(verification.principal_amount)}
              </p>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-slate-500">Total collected</p>
              <p className="mt-1 font-semibold text-emerald-300">
                {formatINR(verification.total_collected)}
              </p>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-slate-500">Outstanding principal</p>
              <p
                className={`mt-1 font-bold ${
                  isEligible ? 'text-emerald-400' : 'text-amber-300'
                }`}
              >
                {formatINR(verification.outstanding_amount)}
              </p>
            </div>
          </div>

          {!isEligible ? (
            <div className="rounded-xl border border-amber-500/20 bg-amber-500/10 p-3 text-xs leading-relaxed text-amber-200">
              This account is not eligible for closure or renewal yet. The outstanding principal must reach{' '}
              <span className="font-semibold">₹0.00</span> before any closure or renewal action can be performed.
            </div>
          ) : (
            <div className="space-y-3 border-t border-slate-800 pt-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-medium text-slate-300">
                  Available actions:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {availableActions.map((action) => (
                    <span
                      key={action}
                      className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] font-medium text-slate-300"
                    >
                      {action}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap gap-3">
                {availableActions.includes('RENEWED') && (
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => {
                      setSelectedAction('RENEWED')
                      setConfirmingClosure(false)
                      setConfirmingRenewal(false)
                      setRenewalFieldErrors({})
                      setSubmitError('')
                    }}
                    className={`rounded-xl border px-4 py-2 text-xs font-semibold transition disabled:opacity-50 ${
                      selectedAction === 'RENEWED'
                        ? 'border-emerald-500 bg-emerald-500 text-slate-950'
                        : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
                    }`}
                  >
                    Renew loan
                  </button>
                )}

                {availableActions.includes('COMPLETELY_CLOSED') && (
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => {
                      setSelectedAction('COMPLETELY_CLOSED')
                      setConfirmingClosure(false)
                      setConfirmingRenewal(false)
                      setSubmitError('')
                    }}
                    className={`rounded-xl border px-4 py-2 text-xs font-semibold transition disabled:opacity-50 ${
                      selectedAction === 'COMPLETELY_CLOSED'
                        ? 'border-rose-500 bg-rose-500 text-white'
                        : 'border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20'
                    }`}
                  >
                    Close account permanently
                  </button>
                )}
              </div>

              {submitError && (
                <div className="flex gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                  <AlertCircle size={16} className="mt-0.5 shrink-0" />
                  <span>{submitError}</span>
                </div>
              )}

              {/* Stage 7: LoanCycle Renewal */}
              {selectedAction === 'RENEWED' &&
                availableActions.includes('RENEWED') && (
                  <form
                    onSubmit={handleRenewalReview}
                    noValidate
                    className="space-y-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4"
                  >
                    <div>
                      <h5 className="text-sm font-semibold text-white">
                        Renew loan (#{verification.cycle_number + 1})
                      </h5>
                      <p className="mt-1 text-xs text-slate-400">
                        Cycle #{verification.cycle_number} is fully repaid ({formatINR(verification.outstanding_amount)} outstanding). It will be closed as RENEWED and a new active cycle will start with inherited terms.
                      </p>
                    </div>

                    {/* Read-only inherited terms */}
                    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                      <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Inherited loan terms (read-only)
                      </p>

                      <div className="grid grid-cols-3 gap-3 text-xs">
                        <div>
                          <p className="text-slate-500">Principal</p>
                          <p className="mt-0.5 font-semibold text-white">
                            {formatINR(verification.principal_amount)}
                          </p>
                        </div>

                        <div>
                          <p className="text-slate-500">Duration</p>
                          <p className="mt-0.5 font-semibold text-white">
                            {verification.duration_days}{' '}
                            {Number(verification.duration_days) === 1
                              ? 'day'
                              : 'days'}
                          </p>
                        </div>

                        <div>
                          <p className="text-slate-500">Interest rate</p>
                          <p className="mt-0.5 font-semibold text-white">
                            {verification.interest_rate}%
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          New disbursement date <span className="text-rose-400">*</span>
                        </label>
                        <input
                          type="date"
                          value={renewalForm.disbursement_date}
                          max={getTodayDate()}
                          disabled={submitting || confirmingRenewal}
                          onChange={(event) => {
                            setRenewalForm((prev) => ({
                              ...prev,
                              disbursement_date: event.target.value,
                            }))
                            setRenewalFieldErrors((prev) => {
                              const next = { ...prev }
                              delete next.disbursement_date
                              return next
                            })
                            setSubmitError('')
                          }}
                          className={`w-full rounded-xl border bg-slate-950 px-3.5 py-2.5 text-sm text-white outline-none transition disabled:opacity-60 ${
                            renewalFieldErrors.disbursement_date
                              ? 'border-rose-500/70 focus:border-rose-400'
                              : 'border-slate-700 focus:border-emerald-500'
                          }`}
                        />
                        {renewalFieldErrors.disbursement_date && (
                          <p className="mt-1 text-xs text-rose-400">
                            {renewalFieldErrors.disbursement_date}
                          </p>
                        )}
                      </div>

                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          Disbursement method (optional)
                        </label>
                        <select
                          value={renewalForm.disbursement_method}
                          disabled={submitting || confirmingRenewal}
                          onChange={(event) => {
                            setRenewalForm((prev) => ({
                              ...prev,
                              disbursement_method: event.target.value,
                            }))
                            setRenewalFieldErrors((prev) => {
                              const next = { ...prev }
                              delete next.disbursement_method
                              return next
                            })
                            setSubmitError('')
                          }}
                          className={`w-full rounded-xl border bg-slate-950 px-3.5 py-2.5 text-sm text-white outline-none transition disabled:opacity-60 ${
                            renewalFieldErrors.disbursement_method
                              ? 'border-rose-500/70 focus:border-rose-400'
                              : 'border-slate-700 focus:border-emerald-500'
                          }`}
                        >
                          <option value="">Not specified</option>
                          <option value="CASH">Cash</option>
                          <option value="UPI">GPay</option>
                        </select>
                        {renewalFieldErrors.disbursement_method && (
                          <p className="mt-1 text-xs text-rose-400">
                            {renewalFieldErrors.disbursement_method}
                          </p>
                        )}
                      </div>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Renewal / closure notes (optional)
                      </label>
                      <textarea
                        value={renewalForm.notes}
                        onChange={(event) => {
                          setRenewalForm((prev) => ({
                            ...prev,
                            notes: event.target.value,
                          }))
                          setRenewalFieldErrors((prev) => {
                            const next = { ...prev }
                            delete next.notes
                            return next
                          })
                        }}
                        rows={2}
                        maxLength={1000}
                        disabled={submitting || confirmingRenewal}
                        placeholder="Optional notes for this renewal..."
                        className={`w-full resize-none rounded-xl border bg-slate-950 px-3.5 py-2.5 text-sm text-white outline-none transition placeholder:text-slate-600 disabled:opacity-60 ${
                          renewalFieldErrors.notes
                            ? 'border-rose-500/70 focus:border-rose-400'
                            : 'border-slate-700 focus:border-emerald-500'
                        }`}
                      />
                      {renewalFieldErrors.notes && (
                        <p className="mt-1 text-xs text-rose-400">
                          {renewalFieldErrors.notes}
                        </p>
                      )}
                    </div>

                    {!confirmingRenewal ? (
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedAction(null)
                            setRenewalFieldErrors({})
                            setSubmitError('')
                          }}
                          disabled={submitting}
                          className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                        >
                          Review renewal
                        </button>
                      </div>
                    ) : (
                      <div className="space-y-3 rounded-xl border border-emerald-500/40 bg-slate-950 p-3.5">
                        <div className="text-xs text-slate-300">
                          <p className="font-semibold text-white">
                            Confirm Loan Renewal
                          </p>
                          <p className="mt-1">
                            Close Cycle #{verification.cycle_number} as{' '}
                            <span className="font-semibold text-indigo-300">
                              RENEWED
                            </span>{' '}
                            and open{' '}
                            <span className="font-semibold text-emerald-300">
                              Cycle #{verification.cycle_number + 1}
                            </span>{' '}
                            with principal {formatINR(verification.principal_amount)}, duration {verification.duration_days} {Number(verification.duration_days) === 1 ? 'day' : 'days'}, interest {verification.interest_rate}%, disbursed on{' '}
                            <span className="font-medium text-white">
                              {formatDate(renewalForm.disbursement_date)}
                            </span>
                            {renewalForm.disbursement_method
                              ? ` via ${renewalForm.disbursement_method}`
                              : ''}
                            .
                          </p>
                        </div>

                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setConfirmingRenewal(false)}
                            disabled={submitting}
                            className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                          >
                            Back
                          </button>
                          <button
                            type="button"
                            onClick={handleRenewalConfirm}
                            disabled={submitting}
                            className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {submitting && (
                              <LoaderCircle size={14} className="animate-spin" />
                            )}
                            {submitting
                              ? 'Processing renewal...'
                              : 'Confirm renewal'}
                          </button>
                        </div>
                      </div>
                    )}
                  </form>
                )}

              {/* Stage 6: Permanent Account Closure */}
              {selectedAction === 'COMPLETELY_CLOSED' &&
                availableActions.includes('COMPLETELY_CLOSED') && (
                  <div className="space-y-4 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4">
                    <div>
                      <h5 className="text-sm font-semibold text-white">
                        Permanent account closure (COMPLETELY_CLOSED)
                      </h5>
                      <p className="mt-1 text-xs text-slate-400">
                        This permanently closes Account #{account.account_number} and Loan #{verification.cycle_number}. No active loan will remain.
                      </p>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Closure notes (optional)
                      </label>
                      <textarea
                        value={closureNotes}
                        onChange={(event) => setClosureNotes(event.target.value)}
                        rows={2}
                        maxLength={1000}
                        disabled={submitting || confirmingClosure}
                        placeholder="Optional notes for permanent closure..."
                        className="w-full resize-none rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-rose-500 disabled:opacity-60"
                      />
                    </div>

                    {!confirmingClosure ? (
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedAction(null)
                            setSubmitError('')
                          }}
                          disabled={submitting}
                          className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmingClosure(true)}
                          className="rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white transition hover:bg-rose-400"
                        >
                          Review closure confirmation
                        </button>
                      </div>
                    ) : (
                      <div className="space-y-3 rounded-xl border border-rose-500/40 bg-slate-950 p-3.5">
                        <div className="flex items-start gap-2.5 text-xs text-rose-200">
                          <AlertTriangle
                            size={16}
                            className="mt-0.5 shrink-0 text-rose-400"
                          />
                          <div>
                            <p className="font-semibold text-white">
                              Confirm permanent account closure
                            </p>
                            <p className="mt-1 text-slate-300">
                              Account #{account.account_number} and Cycle #{verification.cycle_number} will both become{' '}
                              <span className="font-semibold text-rose-300">CLOSED</span>. This action cannot be undone, and the closed account will never be reactivated.
                            </p>
                            {closureNotes.trim() && (
                              <p className="mt-1.5 text-slate-400">
                                Notes: {closureNotes.trim()}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setConfirmingClosure(false)}
                            disabled={submitting}
                            className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                          >
                            Back
                          </button>
                          <button
                            type="button"
                            onClick={handlePermanentClosureConfirm}
                            disabled={submitting}
                            className="flex items-center gap-1.5 rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-400 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {submitting && (
                              <LoaderCircle size={14} className="animate-spin" />
                            )}
                            {submitting
                              ? 'Closing account...'
                              : 'Confirm permanent closure'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
