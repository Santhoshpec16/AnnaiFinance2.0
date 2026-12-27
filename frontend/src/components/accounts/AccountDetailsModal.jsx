import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CalendarDays,
  Check,
  IndianRupee,
  LoaderCircle,
  Pencil,
  RefreshCw,
  TrendingDown,
  TrendingUp,
  Minus,
} from 'lucide-react'

import { getAccountDetails, updateAccount } from '../../api/accounts'
import {
  formatDate,
  formatINR,
  formatNumber,
  formatReferenceNumber,
  getErrorMessage,
  getInitials,
} from '../../utils/accounts'
import { Modal, StatusBadge } from './Modal'
import LoanCycleHistory from './LoanCycleHistory'
import ClosureRenewalSection from './ClosureRenewalSection'

function formatDaysValue(value) {
  if (value === null || value === undefined) return '—'
  return `${value} ${Number(value) === 1 ? 'day' : 'days'}`
}

function DetailItem({ label, value, mono = false }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
      <p className="text-xs text-slate-500">{label}</p>
      <p
        className={`mt-1 break-words text-sm font-medium text-white ${
          mono ? 'font-mono text-xs text-slate-300' : ''
        }`}
      >
        {value ?? '—'}
      </p>
    </div>
  )
}

function ProgressIndicator({ status, differenceDays }) {
  const normalized = String(status || '').toUpperCase()

  const config =
    normalized === 'AHEAD'
      ? {
          icon: TrendingUp,
          textColor: 'text-emerald-400',
          boxClass: 'border-emerald-500/20 bg-emerald-500/10',
          description: 'Repayments are ahead of calendar schedule.',
        }
      : normalized === 'BEHIND'
        ? {
            icon: TrendingDown,
            textColor: 'text-rose-400',
            boxClass: 'border-rose-500/20 bg-rose-500/10',
            description: 'Repayments are behind calendar schedule.',
          }
        : {
            icon: Minus,
            textColor: 'text-sky-400',
            boxClass: 'border-sky-500/20 bg-sky-500/10',
            description: 'Repayments match calendar schedule.',
          }

  const Icon = config.icon
  const formattedDiff = formatNumber(differenceDays, 2)

  return (
    <div
      className={`flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between ${config.boxClass}`}
    >
      <div className="flex items-center gap-3">
        <div className={`rounded-lg bg-slate-950/60 p-2 ${config.textColor}`}>
          <Icon size={18} />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-white">
              Repayment Progress
            </span>
            <StatusBadge status={normalized} variant="progress" />
          </div>
          <p className="mt-1 text-xs text-slate-300">{config.description}</p>
        </div>
      </div>

      <div className="sm:text-right">
        <p className="text-xs text-slate-400">Progress difference</p>
        <p className={`mt-0.5 text-base font-bold ${config.textColor}`}>
          {formattedDiff === '—'
            ? '—'
            : `${formattedDiff} ${Math.abs(Number(differenceDays)) === 1 ? 'day' : 'days'}`}
        </p>
      </div>
    </div>
  )
}

export default function AccountDetailsModal({
  account: initialAccount,
  customer: initialCustomer,
  onClose,
  onUpdated,
}) {
  const accountId = initialAccount?.id

  const [details, setDetails] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)

  const [editingNotes, setEditingNotes] = useState(false)
  const [notesInput, setNotesInput] = useState(initialAccount?.notes || '')
  const [savingNotes, setSavingNotes] = useState(false)
  const [actionError, setActionError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')
 const [refreshWarning, setRefreshWarning] = useState('')

  const fetchDetails = useCallback(
    async ({ suppressLoadError = false } = {}) => {
      if (!accountId) return null

      setLoading(true)
      setLoadError('')

      try {
        const response = await getAccountDetails(accountId)
        setDetails(response)
        setNotesInput(response?.account?.notes || '')
        setRefreshVersion((v) => v + 1)
        return response
      } catch (requestError) {
        if (!suppressLoadError) {
          setLoadError(getErrorMessage(requestError))
        }
        return null
      } finally {
        setLoading(false)
      }
    },
    [accountId],
  )

  useEffect(() => {
    if (!accountId) return undefined

    let active = true

    getAccountDetails(accountId)
      .then((response) => {
        if (!active) return
        setDetails(response)
        setNotesInput(response?.account?.notes || '')
      })
      .catch((requestError) => {
        if (active) {
          setLoadError(getErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [accountId])

  const account = details?.account || initialAccount
  const customer = details?.customer || initialCustomer
  const currentCycle = details?.current_loan_cycle || null
  const financialSummary = details?.financial_summary || null

  const handleSaveNotes = async (event) => {
    event.preventDefault()
    if (savingNotes) return

    setActionError('')
    setActionSuccess('')

    try {
      setSavingNotes(true)

      await updateAccount(account.id, {
        notes: notesInput.trim() || null,
      })

      setEditingNotes(false)
      await fetchDetails()
      await onUpdated()
      setActionSuccess('Account notes updated successfully.')
    } catch (requestError) {
      setActionError(getErrorMessage(requestError))
    } finally {
      setSavingNotes(false)
    }
  }

  const handleLifecycleCompleted = async ({ message }) => {
    setActionError('')
    setActionSuccess('')
    setRefreshWarning('')

    const [detailsResponse, directoryRefreshed] = await Promise.all([
      fetchDetails({ suppressLoadError: true }),
      onUpdated({ suppressPageError: true }),
    ])

    if (!detailsResponse || directoryRefreshed === false) {
      setRefreshWarning(
        'The operation was completed successfully, but the latest account information could not be loaded. Please refresh the account details.',
      )
      return
    }

    if (message) {
      setActionSuccess(message)
    }
  }

  const handleRefreshAll = async () => {
    setActionError('')
    setActionSuccess('')

    const [detailsResponse, directoryRefreshed] = await Promise.all([
      fetchDetails({ suppressLoadError: Boolean(refreshWarning) }),
      onUpdated({ suppressPageError: true }),
    ])

    if (detailsResponse && directoryRefreshed !== false) {
      setRefreshWarning('')
    }
  }

  const dailyCollectionDisplay =
    financialSummary?.daily_collection_amount ??
    currentCycle?.daily_collection_amount ??
    null

  return (
    <Modal
      title="Account details"
      subtitle="View account details, loan progress, and history."
      onClose={onClose}
      size="max-w-3xl"
    >
      <div className="space-y-6">
        {/* Top account header */}
        <div className="flex flex-col justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950 p-4 sm:flex-row sm:items-center">
          <div className="flex min-w-0 items-center gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-emerald-500/10 text-lg font-semibold text-emerald-400">
              {getInitials(customer?.full_name)}
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2.5">
                <h3 className="truncate font-semibold text-white">
                  {customer?.full_name || 'Unknown customer'}{' '}
                  {account?.account_number ? `#${account.account_number}` : ''}
                </h3>
                {account?.status && <StatusBadge status={account.status} />}
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Account #{account?.account_number ?? '—'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={handleRefreshAll}
            disabled={loading}
            className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800 disabled:opacity-50 sm:self-center"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>

        {/* Notifications */}
        {actionError && (
          <div className="flex gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-300">
            <AlertCircle size={18} className="mt-0.5 shrink-0" />
            <span>{actionError}</span>
          </div>
        )}

        {refreshWarning && (
          <div className="flex flex-col justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-sm text-amber-200 sm:flex-row sm:items-center">
            <div className="flex gap-2.5">
              <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-400" />
              <span>{refreshWarning}</span>
            </div>

            <button
              type="button"
              onClick={handleRefreshAll}
              disabled={loading}
              className="inline-flex shrink-0 items-center gap-1.5 self-end rounded-lg border border-amber-500/40 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50 sm:self-center"
            >
              <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
              Retry refresh
            </button>
          </div>
        )}

        {actionSuccess && (
          <div className="flex gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-300">
            <Check size={18} className="mt-0.5 shrink-0" />
            <span>{actionSuccess}</span>
          </div>
        )}

        {loading && !details ? (
          <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-slate-800 bg-slate-950/60 py-14 text-slate-400">
            <LoaderCircle size={24} className="animate-spin text-emerald-400" />
            <span className="text-sm">Loading complete account details...</span>
          </div>
        ) : loadError && !details ? (
          <div className="rounded-xl border border-rose-500/20 bg-rose-500/10 p-5 text-center">
            <AlertCircle size={24} className="mx-auto text-rose-400" />
            <p className="mt-2 text-sm font-medium text-rose-300">{loadError}</p>
            <button
              type="button"
              onClick={fetchDetails}
              className="mt-4 inline-flex items-center gap-2 rounded-lg border border-rose-500/30 px-4 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20"
            >
              <RefreshCw size={14} />
              Retry loading details
            </button>
          </div>
        ) : (
          <>
            {loadError && (
              <div className="flex gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-300">
                <AlertCircle size={18} className="mt-0.5 shrink-0" />
                <span>{loadError}</span>
              </div>
            )}

            {/* Account & Customer information */}
            <section className="space-y-3">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Account information
              </h4>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <DetailItem
                  label="Account number"
                  value={account?.account_number ? `#${account.account_number}` : '—'}
                />
                <DetailItem
                  label="Account status"
                  value={account?.status || '—'}
                />
                <DetailItem
                  label="Created on"
                  value={formatDate(account?.created_at)}
                />
                <DetailItem
                  label="Customer name"
                  value={customer?.full_name || 'Unknown'}
                />
                <DetailItem
                  label="Mobile number"
                  value={customer?.mobile_number || '—'}
                />
                <DetailItem
                  label="Area / locality"
                  value={customer?.area || '—'}
                />
                {customer?.alternate_mobile && (
                  <DetailItem
                    label="Alternate mobile"
                    value={customer.alternate_mobile}
                  />
                )}
              </div>
            </section>

            {/* Account notes */}
            <section>
              <form onSubmit={handleSaveNotes}>
                <div className="mb-2 flex items-center justify-between">
                  <label className="text-sm font-medium text-slate-300">
                    Account notes
                  </label>

                  {!editingNotes && (
                    <button
                      type="button"
                      onClick={() => {
                        setActionSuccess('')
                        setActionError('')
                        setNotesInput(account?.notes || '')
                        setEditingNotes(true)
                      }}
                      className="flex items-center gap-1.5 text-xs font-medium text-emerald-400 transition hover:text-emerald-300"
                    >
                      <Pencil size={13} />
                      Edit notes
                    </button>
                  )}
                </div>

                {editingNotes ? (
                  <>
                    <textarea
                      value={notesInput}
                      onChange={(event) => setNotesInput(event.target.value)}
                      rows={3}
                      maxLength={1000}
                      disabled={savingNotes}
                      placeholder="Add account notes..."
                      className="w-full resize-none rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-emerald-500 disabled:opacity-60"
                    />

                    <div className="mt-3 flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setNotesInput(account?.notes || '')
                          setEditingNotes(false)
                          setActionError('')
                        }}
                        disabled={savingNotes}
                        className="rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                      >
                        Cancel
                      </button>

                      <button
                        type="submit"
                        disabled={savingNotes}
                        className="flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                      >
                        {savingNotes && (
                          <LoaderCircle size={15} className="animate-spin" />
                        )}
                        Save notes
                      </button>
                    </div>
                  </>
                ) : (
                  <div className="min-h-16 rounded-xl border border-slate-800 bg-slate-950 p-4 text-sm leading-6 text-slate-300">
                    {account?.notes || (
                      <span className="italic text-slate-600">
                        No notes added for this account.
                      </span>
                    )}
                  </div>
                )}
              </form>
            </section>

            {/* Closed account notice OR Current LoanCycle & Financial Summary */}
            {account?.status === 'CLOSED' || !currentCycle ? (
              <section className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                <div className="flex items-start gap-3">
                  <CalendarDays
                    size={18}
                    className="mt-0.5 shrink-0 text-slate-400"
                  />
                  <div>
                    <p className="text-sm font-semibold text-slate-200">
                      No active loan
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      {account?.status === 'CLOSED'
                        ? 'This account is permanently closed. Review the loan history below for past loans and closure records.'
                        : 'There is currently no active loan or financial summary for this account.'}
                    </p>
                  </div>
                </div>
              </section>
            ) : (
              <>
                {/* Current LoanCycle */}
                <section className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      <IndianRupee size={14} className="text-emerald-400" />
                      Current loan (#{currentCycle.cycle_number})
                    </h4>
                    <StatusBadge status={currentCycle.status} />
                  </div>

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                    <DetailItem
                      label="Loan number"
                      value={`#${currentCycle.cycle_number}`}
                    />
                    <DetailItem
                      label="Reference No"
                      value={formatReferenceNumber(
                        currentCycle.reference_year,
                        currentCycle.reference_number,
                      )}
                      mono
                    />
                    <DetailItem
                      label="Principal"
                      value={formatINR(currentCycle.principal_amount)}
                    />
                    <DetailItem
                      label="Duration"
                      value={formatDaysValue(currentCycle.duration_days)}
                    />
                    <DetailItem
                      label="Interest rate"
                      value={`${currentCycle.interest_rate}%`}
                    />
                    <DetailItem
                      label="Upfront interest"
                      value={formatINR(currentCycle.upfront_interest)}
                    />
                    <DetailItem
                      label="Net handover"
                      value={formatINR(currentCycle.net_handover_amount)}
                    />
                    <DetailItem
                      label="Daily collection"
                      value={formatINR(dailyCollectionDisplay)}
                    />
                    <DetailItem
                      label="Disbursement date"
                      value={formatDate(currentCycle.disbursement_date)}
                    />
                    <DetailItem
                      label="Disbursement method"
                      value={currentCycle.disbursement_method || 'Not specified'}
                    />
                    <DetailItem
                      label="Loan status"
                      value={currentCycle.status}
                    />
                  </div>
                </section>

                {/* Financial summary */}
                {financialSummary && (
                  <section className="space-y-3">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Financial summary
                    </h4>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                        <p className="text-xs text-slate-500">Principal</p>
                        <p className="mt-1 text-base font-semibold text-white">
                          {formatINR(financialSummary.principal_amount)}
                        </p>
                      </div>

                      <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                        <p className="text-xs text-slate-500">Daily collection</p>
                        <p className="mt-1 text-base font-semibold text-emerald-400">
                          {formatINR(financialSummary.daily_collection_amount)}
                        </p>
                      </div>

                      <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                        <p className="text-xs text-slate-500">Total collected</p>
                        <p className="mt-1 text-base font-semibold text-emerald-300">
                          {formatINR(financialSummary.total_collected)}
                        </p>
                      </div>

                      <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
                        <p className="text-xs text-slate-500">
                          Outstanding principal
                        </p>
                        <p className="mt-1 text-base font-bold text-amber-300">
                          {formatINR(financialSummary.outstanding_principal)}
                        </p>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <DetailItem
                        label="Duration"
                        value={formatDaysValue(financialSummary.duration_days)}
                      />
                      <DetailItem
                        label="Actual elapsed days"
                        value={formatDaysValue(
                          financialSummary.actual_elapsed_days,
                        )}
                      />
                      <DetailItem
                        label="Actual remaining days"
                        value={formatDaysValue(
                          financialSummary.actual_remaining_days,
                        )}
                      />
                      <DetailItem
                        label="Days beyond duration"
                        value={formatDaysValue(
                          financialSummary.days_beyond_duration,
                        )}
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <DetailItem
                        label="Amount-wise remaining days"
                        value={
                          financialSummary.amount_wise_remaining_days !== null &&
                          financialSummary.amount_wise_remaining_days !==
                            undefined
                            ? `${formatNumber(
                                financialSummary.amount_wise_remaining_days,
                                2,
                              )} ${
                                Number(
                                  financialSummary.amount_wise_remaining_days,
                                ) === 1
                                  ? 'day'
                                  : 'days'
                              }`
                            : '—'
                        }
                      />
                      <DetailItem
                        label="Total leave days"
                        value={formatDaysValue(financialSummary.total_leave_days)}
                      />
                      <DetailItem
                        label="Actual completion date"
                        value={
                          financialSummary.actual_completion_date
                            ? formatDate(financialSummary.actual_completion_date)
                            : 'Not completed yet'
                        }
                      />
                      <DetailItem
                        label="Actual repayment duration"
                        value={
                          financialSummary.actual_repayment_duration_days !==
                            null &&
                          financialSummary.actual_repayment_duration_days !==
                            undefined
                            ? formatDaysValue(
                                financialSummary.actual_repayment_duration_days,
                              )
                            : 'In progress'
                        }
                      />
                    </div>

                    <ProgressIndicator
                      status={financialSummary.progress_status}
                      differenceDays={financialSummary.progress_difference_days}
                    />
                  </section>
                )}
              </>
            )}

            {/* Closure & Renewal Eligibility / Actions */}
            {!refreshWarning && (
              <ClosureRenewalSection
                key={`${account?.id || 'none'}-${refreshVersion}`}
                account={account}
                onCompleted={handleLifecycleCompleted}
              />
            )}

            {/* LoanCycle History */}
            <LoanCycleHistory
              history={details?.loan_cycle_history || []}
              currentCycleId={currentCycle?.id || null}
            />
          </>
        )}
      </div>
    </Modal>
  )
}
