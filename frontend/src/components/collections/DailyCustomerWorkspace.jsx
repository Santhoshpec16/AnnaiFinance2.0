import { useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Phone,
  Plus,
  RefreshCw,
  RotateCcw,
  X,
} from 'lucide-react'

import {
  completeCustomerCollection,
  markCustomerLeave,
  submitCustomerCollection,
} from '../../api/collections'
import {
  buildSubmissionFingerprint,
  createIdempotencyKey,
  formatAccountName,
  formatAmountForInput,
  formatINR,
  formatLongDate,
  formatPaiseAsINR,
  formatPaiseToDecimalString,
  getCollectionErrorMessage,
  getCustomerLeaveDraftConflicts,
  reconcileRefreshedAccounts,
  toPaise,
  validatePaymentEntry,
} from '../../utils/collections'
import CollectionReviewModal from './CollectionReviewModal'
import CollectionStatusBadge from './CollectionStatusBadge'
import CompleteCollectionModal from './CompleteCollectionModal'
import CustomerLeaveModal from './CustomerLeaveModal'
import LeaveMarkModal from './LeaveMarkModal'
import LeaveOverrideModal from './LeaveOverrideModal'

const createInitialDrafts = (accounts = []) => {
  const next = {}
  for (const account of accounts) {
    next[account.account_id] = {
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      actionMode: 'NONE', // 'NONE' | 'LEAVE'
      leaveReason: '',
      addPaymentOpen: false,
      overrideConfirmed: false,
      amountFocused: false,
      amountTouched: false,
    }
  }
  return next
}

const matchesStatusFilter = (account, statusFilter) => {
  if (statusFilter === 'ALL') return true
  if (statusFilter === 'COLLECTED') return account.daily_status === 'COLLECTED'
  if (statusFilter === 'LEAVE') return account.daily_status === 'LEAVE'
  if (statusFilter === 'UNMARKED') return account.daily_status === null
  return true
}

const getRowInlineValidation = (account, draft) => {
  if (!draft) {
    return { inlineError: '', blockingError: '', valid: true, amountPaise: null }
  }

  // Read-only / Leave states need no payment validation
  if (
    (account.daily_status === 'COLLECTED' && !draft.addPaymentOpen) ||
    (account.daily_status === 'LEAVE' && !draft.overrideConfirmed) ||
    draft.actionMode === 'LEAVE'
  ) {
    return { inlineError: '', blockingError: '', valid: true, amountPaise: null }
  }

  const outstandingPaise = toPaise(account.outstanding_principal)
  if (outstandingPaise !== null && outstandingPaise <= 0n) {
    return {
      inlineError: '',
      blockingError: '',
      valid: true,
      amountPaise: null,
      fullyRepaid: true,
    }
  }

  const defaultStr = formatAmountForInput(account.daily_collection_amount)
  const trimmed = String(draft.amountInput ?? '').trim()
  const methodSelected =
    draft.paymentMethod === 'CASH' || draft.paymentMethod === 'UPI'
  const modifiedAmount = trimmed !== defaultStr

  // Unmodified row with no payment method means user has chosen no action for this account
  if (!methodSelected && !modifiedAmount) {
    return { inlineError: '', blockingError: '', valid: true, amountPaise: null }
  }

  const validation = validatePaymentEntry(
    draft.amountInput,
    account.daily_collection_amount,
    account.outstanding_principal,
  )

  if (!validation.valid) {
    // Avoid premature errors while user is actively typing an incomplete number
    const dailyPaise = toPaise(account.daily_collection_amount)
    const isEmptyWhileTyping = draft.amountFocused && trimmed === ''
    const isTrailingDotWhileTyping =
      draft.amountFocused && /^\d+\.$/.test(trimmed)
    const isShortPrefixWhileTyping =
      draft.amountFocused &&
      validation.amountPaise !== null &&
      dailyPaise !== null &&
      validation.amountPaise < dailyPaise &&
      trimmed.length < defaultStr.length &&
      (outstandingPaise === null || validation.amountPaise <= outstandingPaise)

    const suppressWhileTyping =
      !draft.amountTouched &&
      (isEmptyWhileTyping || isTrailingDotWhileTyping || isShortPrefixWhileTyping)

    return {
      inlineError: suppressWhileTyping ? '' : validation.error,
      blockingError: validation.error,
      valid: false,
      amountPaise: validation.amountPaise,
    }
  }

  // Amount was edited from default, but method wasn't picked yet
  if (modifiedAmount && !methodSelected) {
    const promptMsg = 'Select Cash or GPay to record this payment.'
    return {
      inlineError: !draft.amountFocused || draft.amountTouched ? promptMsg : '',
      blockingError: promptMsg,
      valid: false,
      amountPaise: validation.amountPaise,
      needsMethod: true,
    }
  }

  return {
    inlineError: '',
    blockingError: '',
    valid: true,
    amountPaise: validation.amountPaise,
  }
}

export default function DailyCustomerWorkspace({
  selectedCustomerSummary,
  customerData,
  collectionDate,
  todayDate,
  statusFilter,
  loading,
  error,
  onRetryLoad,
  onRefreshCustomerData,
  onCustomerLeaveCompleted,
  onBackToCustomers,
  onSubmissionSuccess,
}) {
  const [drafts, setDrafts] = useState(() =>
    createInitialDrafts(customerData?.accounts || []),
  )
  const [showAllAccounts, setShowAllAccounts] = useState(
    statusFilter === 'ALL',
  )
  const [leaveModalAccount, setLeaveModalAccount] = useState(null)
  const [overrideModalAccount, setOverrideModalAccount] = useState(null)
  const [reviewOpen, setReviewOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState('')
  const [submitConflict, setSubmitConflict] = useState(false)
  const [refreshingCustomer, setRefreshingCustomer] = useState(false)
  const [refreshCustomerError, setRefreshCustomerError] = useState('')
  const [refreshNotices, setRefreshNotices] = useState([])
  const [refreshStatusMessage, setRefreshStatusMessage] = useState('')
  const [customerLeaveModalOpen, setCustomerLeaveModalOpen] = useState(false)
  const [submittingCustomerLeave, setSubmittingCustomerLeave] = useState(false)
  const [customerLeaveError, setCustomerLeaveError] = useState('')
  const [customerLeaveConflict, setCustomerLeaveConflict] = useState(false)
  const [customerLeaveSuccess, setCustomerLeaveSuccess] = useState('')
  const [customerLeaveWarning, setCustomerLeaveWarning] = useState('')
  const [completeCollectionModalOpen, setCompleteCollectionModalOpen] =
    useState(false)
  const [submittingCompleteCollection, setSubmittingCompleteCollection] =
    useState(false)
  const [completeCollectionError, setCompleteCollectionError] = useState('')
  const [completeCollectionConflict, setCompleteCollectionConflict] =
    useState(false)
  const completeCollectionIdempotencyRef = useRef({
    fingerprint: null,
    key: null,
  })

  const idempotencyCacheRef = useRef({
    fingerprint: null,
    key: null,
  })

  const customerName =
    customerData?.customer_name ||
    selectedCustomerSummary?.customer_name ||
    'Customer'
  const mobileNumber =
    customerData?.mobile_number ||
    selectedCustomerSummary?.mobile_number ||
    '—'

  const allAccounts = useMemo(
    () => customerData?.accounts || [],
    [customerData],
  )

  const displayedAccounts = useMemo(() => {
    if (showAllAccounts || statusFilter === 'ALL') {
      return allAccounts
    }
    return allAccounts.filter((account) =>
      matchesStatusFilter(account, statusFilter),
    )
  }, [allAccounts, showAllAccounts, statusFilter])

  const displayedAccountIds = useMemo(
    () => new Set(displayedAccounts.map((account) => account.account_id)),
    [displayedAccounts],
  )

  const customerAccountCounts = useMemo(() => {
    let unmarkedCount = 0
    let collectedCount = 0
    let existingLeaveCount = 0

    for (const account of allAccounts) {
      if (account.daily_status === 'COLLECTED') {
        collectedCount += 1
      } else if (account.daily_status === 'LEAVE') {
        existingLeaveCount += 1
      } else {
        unmarkedCount += 1
      }
    }

    return {
      unmarkedCount,
      collectedCount,
      existingLeaveCount,
    }
  }, [allAccounts])

  const customerLeaveDraftConflicts = useMemo(
    () => getCustomerLeaveDraftConflicts(allAccounts, drafts, customerName),
    [allAccounts, drafts, customerName],
  )

  const eligibleCompleteCollectionAccounts = useMemo(
    () =>
      allAccounts.filter((account) => {
        if (account.daily_status === 'LEAVE' || account.daily_status === 'COLLECTED') {
          return false
        }
        const outstanding = toPaise(account.outstanding_principal)
        const daily = toPaise(account.daily_collection_amount)
        return (
          outstanding !== null &&
          daily !== null &&
          outstanding > 0n &&
          daily > 0n &&
          daily <= outstanding
        )
      }),
    [allAccounts],
  )

  const isBackdated = collectionDate < todayDate

  const updateDraft = (accountId, patch) => {
    setDrafts((previous) => ({
      ...previous,
      [accountId]: {
        ...previous[accountId],
        ...patch,
      },
    }))
  }

  const handleConfirmLeave = (accountId, reason) => {
    updateDraft(accountId, {
      actionMode: 'LEAVE',
      leaveReason: reason,
      paymentMethod: '',
      overrideConfirmed: false,
    })
    setLeaveModalAccount(null)
  }

  const handleUndoLeave = (account) => {
    updateDraft(account.account_id, {
      actionMode: 'NONE',
      leaveReason: '',
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      amountTouched: false,
    })
  }

  const handleConfirmOverride = (accountId) => {
    const account = allAccounts.find((item) => item.account_id === accountId)
    const existing = drafts[accountId]
    const defaultStr = formatAmountForInput(account?.daily_collection_amount)
    const hasPreservedInput =
      Boolean(existing) &&
      (existing.paymentMethod === 'CASH' ||
        existing.paymentMethod === 'UPI' ||
        (String(existing.amountInput ?? '').trim() !== defaultStr &&
          Boolean(existing.amountTouched)))

    updateDraft(accountId, {
      overrideConfirmed: true,
      actionMode: 'NONE',
      amountInput: hasPreservedInput
        ? existing.amountInput
        : formatAmountForInput(account?.daily_collection_amount),
      paymentMethod: hasPreservedInput ? existing.paymentMethod : '',
      amountTouched: Boolean(hasPreservedInput),
    })
    setOverrideModalAccount(null)
  }

  const handleRevertOverride = (account) => {
    updateDraft(account.account_id, {
      overrideConfirmed: false,
      actionMode: 'NONE',
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      amountTouched: false,
    })
  }

  const handleResetRowAmount = (account) => {
    updateDraft(account.account_id, {
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      amountTouched: false,
    })
  }

  const handleOpenAdditionalPayment = (account) => {
    updateDraft(account.account_id, {
      addPaymentOpen: true,
      actionMode: 'NONE',
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      amountFocused: false,
      amountTouched: false,
    })
  }

  const handleCancelAdditionalPayment = (account) => {
    updateDraft(account.account_id, {
      addPaymentOpen: false,
      amountInput: formatAmountForInput(account.daily_collection_amount),
      paymentMethod: '',
      amountFocused: false,
      amountTouched: false,
    })
  }

  const preparedSummary = useMemo(() => {
    const paymentItems = []
    const leaveItems = []
    const hiddenErrorItems = []
    let totalPaymentPaise = 0n
    let hasValidationErrors = false

    for (const account of allAccounts) {
      const draft = drafts[account.account_id]
      if (!draft) continue

      const isHidden = !displayedAccountIds.has(account.account_id)
      const isCollected = account.daily_status === 'COLLECTED'

      if (isCollected && !draft.addPaymentOpen) {
        continue
      }

      if (
        !isCollected &&
        draft.actionMode === 'LEAVE' &&
        account.daily_status === null
      ) {
        leaveItems.push({
          account,
          reason: draft.leaveReason,
          isHidden,
        })
        continue
      }

      if (account.daily_status === 'LEAVE' && !draft.overrideConfirmed) {
        continue
      }

      const rowCheck = getRowInlineValidation(account, draft)
      if (!rowCheck.valid) {
        hasValidationErrors = true
        if (isHidden) {
          hiddenErrorItems.push({
            account,
            error: rowCheck.blockingError,
          })
        }
        continue
      }

      if (
        (draft.paymentMethod === 'CASH' || draft.paymentMethod === 'UPI') &&
        rowCheck.amountPaise !== null
      ) {
        totalPaymentPaise += rowCheck.amountPaise
        paymentItems.push({
          account,
          amountPaise: rowCheck.amountPaise,
          paymentMethod: draft.paymentMethod,
          isLeaveOverride: account.daily_status === 'LEAVE',
          isAdditionalPayment: isCollected,
          isHidden,
        })
      }
    }

    const hiddenPreparedCount =
      paymentItems.filter((item) => item.isHidden).length +
      leaveItems.filter((item) => item.isHidden).length

    return {
      paymentItems,
      leaveItems,
      hiddenErrorItems,
      hiddenPreparedCount,
      totalPaymentPaise,
      hasValidationErrors,
      preparedCount: paymentItems.length + leaveItems.length,
    }
  }, [allAccounts, displayedAccountIds, drafts])

  const handleOpenReview = () => {
    // Mark all rows with partial/incomplete input as touched so any hidden error surfaces
    setDrafts((previous) => {
      const next = { ...previous }
      for (const account of allAccounts) {
        const draft = next[account.account_id]
        if (!draft) continue
        const defaultStr = formatAmountForInput(account.daily_collection_amount)
        if (
          draft.paymentMethod !== '' ||
          String(draft.amountInput ?? '').trim() !== defaultStr
        ) {
          next[account.account_id] = { ...draft, amountTouched: true }
        }
      }
      return next
    })

    if (
      preparedSummary.hasValidationErrors ||
      preparedSummary.preparedCount === 0
    ) {
      return
    }

    setSubmitError('')
    setSubmitConflict(false)
    setRefreshCustomerError('')
    setReviewOpen(true)
  }

  const handleRefreshCustomerData = async ({ keepCustomerLeaveOpen = false } = {}) => {
    if (
      !onRefreshCustomerData ||
      refreshingCustomer ||
      submitting ||
      submittingCustomerLeave
    ) {
      return
    }

    setRefreshingCustomer(true)
    setRefreshCustomerError('')
    setRefreshStatusMessage('')

    try {
      const prevAccounts = allAccounts
      const nextData = await onRefreshCustomerData()
      if (!nextData) {
        return
      }

      const { nextDrafts, notices } = reconcileRefreshedAccounts(
        prevAccounts,
        nextData.accounts || [],
        drafts,
        customerName,
      )

      setDrafts(nextDrafts)
      setRefreshNotices(notices)
      setRefreshStatusMessage(
        notices.length > 0
          ? 'Latest customer data loaded. Please review the changes below; your local entries were preserved.'
          : 'Latest customer data loaded. Your draft entries were preserved.',
      )
      setSubmitConflict(false)
      setSubmitError('')
      setReviewOpen(false)
      if (keepCustomerLeaveOpen) {
        setCustomerLeaveError('')
        setCustomerLeaveConflict(false)
      }
    } catch (refreshErr) {
      const msg = getCollectionErrorMessage(refreshErr)
      if (keepCustomerLeaveOpen) {
        setCustomerLeaveError(msg)
      } else {
        setRefreshCustomerError(msg)
      }
    } finally {
      setRefreshingCustomer(false)
    }
  }

  const handleClearWorkspaceDrafts = () => {
    setDrafts(createInitialDrafts(allAccounts))
    setSubmitConflict(false)
    setSubmitError('')
    setRefreshNotices([])
    setRefreshStatusMessage('')
    setCustomerLeaveError('')
    setCustomerLeaveConflict(false)
    idempotencyCacheRef.current = { fingerprint: null, key: null }
  }

  const handleConfirmCompleteCollection = async (paymentMethod) => {
    if (
      submittingCompleteCollection ||
      refreshingCustomer ||
      submitting ||
      submittingCustomerLeave ||
      eligibleCompleteCollectionAccounts.length === 0
    ) {
      return
    }

    const fingerprint = `${customerData.customer_id}:${collectionDate}:${paymentMethod}`
    let idempotencyKey = completeCollectionIdempotencyRef.current.key
    if (
      !idempotencyKey ||
      completeCollectionIdempotencyRef.current.fingerprint !== fingerprint
    ) {
      idempotencyKey = createIdempotencyKey()
      completeCollectionIdempotencyRef.current = {
        fingerprint,
        key: idempotencyKey,
      }
    }

    setSubmittingCompleteCollection(true)
    setCompleteCollectionError('')
    setCompleteCollectionConflict(false)

    try {
      const response = await completeCustomerCollection(
        customerData.customer_id,
        {
          payment_method: paymentMethod,
          collection_date: collectionDate,
          idempotency_key: idempotencyKey,
        },
      )

      const methodLabel =
        response?.payment_method === 'UPI' ? 'GPay' : 'Cash'
      const count = Number(response?.accounts_collected ?? 0)
      const amountLabel = formatINR(response?.total_amount)
      const message = `${amountLabel} collected successfully from ${count} account${
        count === 1 ? '' : 's'
      } using ${methodLabel}.`

      setCompleteCollectionModalOpen(false)
      setCustomerLeaveSuccess(message)
      setCustomerLeaveWarning('')
      setRefreshNotices([])
      setRefreshStatusMessage('')
      setRefreshCustomerError('')
      setSubmitConflict(false)
      setSubmitError('')
      completeCollectionIdempotencyRef.current = {
        fingerprint: null,
        key: null,
      }

      try {
        const [nextWorkspaceData, listRefreshed] = await Promise.all([
          onRefreshCustomerData(),
          onCustomerLeaveCompleted ? onCustomerLeaveCompleted() : true,
        ])

        if (nextWorkspaceData?.accounts) {
          setDrafts(createInitialDrafts(nextWorkspaceData.accounts))
        }

        if (!nextWorkspaceData || listRefreshed === false) {
          setCustomerLeaveWarning(
            'Collection was recorded, but the latest statuses could not be fully refreshed. Please click Refresh.',
          )
        }
      } catch {
        setCustomerLeaveWarning(
          'Collection was recorded, but the latest account data could not be loaded. Please click Refresh.',
        )
      }
    } catch (err) {
      const status = err?.response?.status
      setCompleteCollectionConflict(status === 409 || status === 404)
      setCompleteCollectionError(getCollectionErrorMessage(err))
    } finally {
      setSubmittingCompleteCollection(false)
    }
  }

  const handleConfirmCustomerLeave = async (reason) => {
    if (
      submittingCustomerLeave ||
      submitting ||
      refreshingCustomer ||
      customerLeaveDraftConflicts.length > 0
    ) {
      return
    }

    setSubmittingCustomerLeave(true)
    setCustomerLeaveError('')
    setCustomerLeaveConflict(false)

    try {
      const response = await markCustomerLeave({
        customer_id: customerData.customer_id,
        collection_date: collectionDate,
        reason,
      })

      const createdCount = Number(response?.created_count || 0)
      const skippedCount = Number(response?.skipped_count || 0)

      let message = ''
      if (createdCount > 0 && skippedCount > 0) {
        message = `Marked ${createdCount} account${
          createdCount === 1 ? '' : 's'
        } as Leave for ${customerName} (${skippedCount} existing status${
          skippedCount === 1 ? '' : 'es'
        } preserved).`
      } else if (createdCount > 0) {
        message = `Marked ${createdCount} account${
          createdCount === 1 ? '' : 's'
        } as Leave for ${customerName}.`
      } else {
        message = `No unmarked accounts were marked as Leave for ${customerName} (${skippedCount} existing status${
          skippedCount === 1 ? '' : 'es'
        } unchanged).`
      }

      setCustomerLeaveModalOpen(false)
      setCustomerLeaveSuccess(message)
      setCustomerLeaveWarning('')
      setRefreshNotices([])
      setRefreshStatusMessage('')
      setRefreshCustomerError('')
      setSubmitConflict(false)
      setSubmitError('')
      idempotencyCacheRef.current = { fingerprint: null, key: null }

      try {
        const [nextWorkspaceData, listRefreshed] = await Promise.all([
          onRefreshCustomerData(),
          onCustomerLeaveCompleted ? onCustomerLeaveCompleted() : true,
        ])

        if (nextWorkspaceData?.accounts) {
          setDrafts(createInitialDrafts(nextWorkspaceData.accounts))
        }

        if (!nextWorkspaceData || listRefreshed === false) {
          setCustomerLeaveWarning(
            'Customer leave was recorded, but the latest statuses could not be fully refreshed. Please click Refresh.',
          )
        }
      } catch {
        setCustomerLeaveWarning(
          'Customer leave was recorded, but the latest account data could not be loaded. Please click Refresh.',
        )
      }
    } catch (err) {
      const status = err?.response?.status
      setCustomerLeaveConflict(status === 409 || status === 404)
      setCustomerLeaveError(getCollectionErrorMessage(err))
    } finally {
      setSubmittingCustomerLeave(false)
    }
  }

  const handleConfirmSubmit = async () => {
    if (submitting || refreshingCustomer || preparedSummary.preparedCount === 0) {
      return
    }

    const payloadCore = {
      customer_id: customerData.customer_id,
      collection_date: collectionDate,
      payments: preparedSummary.paymentItems.map((item) => ({
        loan_cycle_id: item.account.loan_cycle_id,
        amount: formatPaiseToDecimalString(item.amountPaise),
        payment_method: item.paymentMethod,
      })),
      leave_actions: preparedSummary.leaveItems.map((item) => ({
        account_id: item.account.account_id,
        reason: item.reason ? item.reason.trim() : null,
      })),
      confirm_leave_override: preparedSummary.paymentItems.some(
        (item) => item.isLeaveOverride,
      ),
    }

    const fingerprint = buildSubmissionFingerprint(payloadCore)
    let idempotencyKey = idempotencyCacheRef.current.key

    if (
      !idempotencyKey ||
      idempotencyCacheRef.current.fingerprint !== fingerprint
    ) {
      idempotencyKey = createIdempotencyKey()
      idempotencyCacheRef.current = {
        fingerprint,
        key: idempotencyKey,
      }
    }

    setSubmitting(true)
    setSubmitError('')
    setSubmitConflict(false)
    setRefreshCustomerError('')

    try {
      const response = await submitCustomerCollection({
        ...payloadCore,
        idempotency_key: idempotencyKey,
      })

      idempotencyCacheRef.current = { fingerprint: null, key: null }
      setReviewOpen(false)
      onSubmissionSuccess(response, customerName)
    } catch (submissionErr) {
      const status = submissionErr?.response?.status
      setSubmitConflict(status === 409)
      setSubmitError(getCollectionErrorMessage(submissionErr))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Workspace Header */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:p-5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <button
              type="button"
              onClick={onBackToCustomers}
              className="mt-0.5 inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white"
            >
              <ArrowLeft size={14} />
              Back to Customers
            </button>

            <div className="min-w-0">
              <h2 className="truncate text-lg sm:text-xl font-bold text-white">
                {customerName}
              </h2>
              <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <Phone size={12} />
                  {mobileNumber}
                </span>
                <span className="text-slate-600">·</span>
                <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                  <CalendarDays size={12} />
                  {formatLongDate(collectionDate)}
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 self-start sm:self-center">
            {statusFilter !== 'ALL' && allAccounts.length > 0 && (
              <>
                <span className="rounded-lg border border-slate-700 bg-slate-950/60 px-2.5 py-1 text-xs text-slate-300">
                  {showAllAccounts
                    ? `Showing all ${allAccounts.length} accounts`
                    : `Filter: ${statusFilter.charAt(0) + statusFilter.slice(1).toLowerCase()} (${displayedAccounts.length} of ${allAccounts.length})`}
                </span>
                <button
                  type="button"
                  onClick={() => setShowAllAccounts((prev) => !prev)}
                  className="text-xs font-semibold text-emerald-400 hover:text-emerald-300"
                >
                  {showAllAccounts ? 'Apply filter' : 'Show all'}
                </button>
              </>
            )}

            {!loading && !error && allAccounts.length > 0 && (
              <>
                <button
                  type="button"
                  disabled={
                    refreshingCustomer ||
                    submitting ||
                    submittingCustomerLeave ||
                    submittingCompleteCollection
                  }
                  onClick={() => {
                    setCompleteCollectionError('')
                    setCompleteCollectionConflict(false)
                    setCompleteCollectionModalOpen(true)
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500 hover:text-slate-950 disabled:opacity-50"
                >
                  <CheckCircle2 size={13} />
                  Mark Customer Full Payment
                </button>

                <button
                  type="button"
                  disabled={
                    refreshingCustomer ||
                    submitting ||
                    submittingCustomerLeave ||
                    submittingCompleteCollection
                  }
                  onClick={() => {
                    setCustomerLeaveError('')
                    setCustomerLeaveConflict(false)
                    setCustomerLeaveModalOpen(true)
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/35 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-300 transition hover:bg-amber-500 hover:text-slate-950 disabled:opacity-50"
                >
                  <CalendarDays size={13} />
                  Mark Customer Leave
                </button>

                <button
                  type="button"
                  disabled={
                    refreshingCustomer ||
                    submitting ||
                    submittingCustomerLeave ||
                    submittingCompleteCollection
                  }
                  onClick={() => handleRefreshCustomerData()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
                >
                  <RefreshCw
                    size={13}
                    className={refreshingCustomer ? 'animate-spin' : ''}
                  />
                  {refreshingCustomer ? 'Refreshing...' : 'Refresh'}
                </button>
              </>
            )}
          </div>
        </div>

        {isBackdated && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-500/25 bg-amber-500/10 px-3.5 py-2 text-xs text-amber-200">
            <CalendarDays size={14} className="shrink-0 text-amber-400" />
            <span>
              Recording collection for {formatLongDate(collectionDate)}.
            </span>
          </div>
        )}
      </div>

      {/* Customer-level Leave success & refresh warnings */}
      {customerLeaveSuccess && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={18} className="shrink-0 text-emerald-400" />
            <span>{customerLeaveSuccess}</span>
          </div>

          <button
            type="button"
            onClick={() => setCustomerLeaveSuccess('')}
            className="rounded-lg p-1 text-emerald-300/80 hover:bg-emerald-500/20 hover:text-white"
            aria-label="Dismiss customer leave notification"
          >
            <X size={15} />
          </button>
        </div>
      )}

      {customerLeaveWarning && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-sm text-amber-200">
          <div className="flex items-center gap-2">
            <AlertTriangle size={17} className="shrink-0 text-amber-400" />
            <span>{customerLeaveWarning}</span>
          </div>

          <button
            type="button"
            disabled={refreshingCustomer || submitting || submittingCustomerLeave}
            onClick={() => {
              setCustomerLeaveWarning('')
              handleRefreshCustomerData()
            }}
            className="self-end sm:self-center rounded-lg border border-amber-500/40 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50"
          >
            Refresh
          </button>
        </div>
      )}

      {/* 409 Conflict Banner inside Workspace (if user returned from Review Modal) */}
      {submitConflict && !reviewOpen && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
          <div className="flex items-start gap-2.5 text-sm text-rose-200">
            <AlertCircle size={18} className="mt-0.5 shrink-0 text-rose-400" />
            <div>
              <p className="font-semibold text-rose-300">
                Submission conflict detected
              </p>
              <p className="mt-0.5 text-rose-200/90">
                {submitError ||
                  'One or more account statuses changed on the server. Refresh customer data to review changes without losing your draft.'}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={
              refreshingCustomer || submitting || submittingCustomerLeave
            }
            onClick={() => handleRefreshCustomerData()}
            className="inline-flex shrink-0 items-center gap-1.5 self-end sm:self-center rounded-lg border border-amber-400/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25 disabled:opacity-50"
          >
            <RefreshCw
              size={13}
              className={refreshingCustomer ? 'animate-spin' : ''}
            />
            {refreshingCustomer ? 'Refreshing...' : 'Refresh Customer Data'}
          </button>
        </div>
      )}

      {/* Refresh Error */}
      {refreshCustomerError && !reviewOpen && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/25 bg-rose-500/10 p-3.5 text-sm text-rose-300">
          <div className="flex items-center gap-2">
            <AlertCircle size={16} className="shrink-0" />
            <span>{refreshCustomerError}</span>
          </div>

          <button
            type="button"
            onClick={() => setRefreshCustomerError('')}
            className="rounded-lg p-1 text-rose-300/80 hover:bg-rose-500/20 hover:text-white"
            aria-label="Dismiss refresh error"
          >
            <X size={15} />
          </button>
        </div>
      )}

      {/* Post-refresh reconciliation status & notices */}
      {(refreshStatusMessage || refreshNotices.length > 0) && (
        <div
          className={`rounded-xl border p-4 space-y-2 ${
            refreshNotices.length > 0
              ? 'border-amber-500/30 bg-amber-500/10 text-amber-100'
              : 'border-emerald-500/25 bg-emerald-500/10 text-emerald-200'
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2 text-sm">
              {refreshNotices.length > 0 ? (
                <AlertTriangle
                  size={17}
                  className="mt-0.5 shrink-0 text-amber-400"
                />
              ) : (
                <CheckCircle2
                  size={17}
                  className="mt-0.5 shrink-0 text-emerald-400"
                />
              )}
              <span className="font-medium">
                {refreshStatusMessage ||
                  'Latest customer data loaded. Your draft entries were preserved.'}
              </span>
            </div>

            <button
              type="button"
              onClick={() => {
                setRefreshStatusMessage('')
                setRefreshNotices([])
              }}
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-800/60 hover:text-white"
              aria-label="Dismiss update notices"
            >
              <X size={15} />
            </button>
          </div>

          {refreshNotices.length > 0 && (
            <ul className="list-disc pl-6 space-y-1 text-xs text-amber-200/95">
              {refreshNotices.map((notice, index) => (
                <li key={index}>{notice}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center">
          <RefreshCw
            size={24}
            className="mx-auto animate-spin text-emerald-400"
          />
          <p className="mt-3 text-sm text-slate-400">
            Loading customer accounts...
          </p>
        </div>
      )}

      {/* Error */}
      {!loading && error && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-rose-500/25 bg-rose-500/10 p-4">
          <div className="flex items-center gap-2 text-sm text-rose-300">
            <AlertCircle size={18} className="shrink-0" />
            <span>{error}</span>
          </div>

          <button
            type="button"
            onClick={onRetryLoad}
            className="self-end sm:self-center rounded-lg border border-rose-500/30 px-3 py-1.5 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/20"
          >
            Retry
          </button>
        </div>
      )}

      {/* Empty accounts state */}
      {!loading && !error && displayedAccounts.length === 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center">
          <p className="text-sm text-slate-300">
            {allAccounts.length === 0
              ? 'No eligible active accounts available for this date.'
              : `No accounts match the ${statusFilter.toLowerCase()} filter for this date.`}
          </p>
          {allAccounts.length > 0 && !showAllAccounts && (
            <button
              type="button"
              onClick={() => setShowAllAccounts(true)}
              className="mt-3 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
            >
              Show all accounts
            </button>
          )}
        </div>
      )}

      {/* Accounts Collection Rows */}
      {!loading && !error && displayedAccounts.length > 0 && (
        <>
          {/* Desktop Compact Rows */}
          <div className="hidden md:block overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-slate-900/90 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3.5 font-semibold">Account</th>
                  <th className="px-5 py-3.5 font-semibold text-right">
                    Daily Amount
                  </th>
                  <th className="px-5 py-3.5 font-semibold">Payment Amount</th>
                  <th className="px-5 py-3.5 font-semibold">Method</th>
                  <th className="px-5 py-3.5 text-right font-semibold">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {displayedAccounts.map((account) => {
                  const draft = drafts[account.account_id] || {}
                  const validation = getRowInlineValidation(account, draft)
                  const accountDisplayName = formatAccountName(
                    customerName,
                    account.account_number,
                  )
                  const outstandingPaise = toPaise(account.outstanding_principal)
                  const isRowFullyRepaid =
                    outstandingPaise !== null && outstandingPaise <= 0n
                  const isCollected = account.daily_status === 'COLLECTED'
                  const isCollectedAddingPayment =
                    isCollected && Boolean(draft.addPaymentOpen)
                  const isCollectedReadOnly =
                    isCollected && !isCollectedAddingPayment
                  const isExistingLeave =
                    account.daily_status === 'LEAVE' && !draft.overrideConfirmed
                  const isStagedLeave =
                    draft.actionMode === 'LEAVE' && account.daily_status === null

                  return (
                    <tr
                      key={account.account_id}
                      className="align-top transition hover:bg-slate-800/30"
                    >
                      <td className="px-5 py-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-white">
                            {accountDisplayName}
                          </span>
                          {isCollected && (
                            <CollectionStatusBadge status="COLLECTED" />
                          )}
                          {isExistingLeave && (
                            <CollectionStatusBadge status="LEAVE" />
                          )}
                          {isStagedLeave && (
                            <CollectionStatusBadge
                              status="LEAVE"
                              labelOverride="Leave Selected"
                            />
                          )}
                          {draft.overrideConfirmed && (
                            <span className="rounded-md bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                              Override Leave
                            </span>
                          )}
                        </div>
                        {isCollectedAddingPayment && (
                          <p className="mt-1 text-xs text-slate-400">
                            Today: {formatINR(account.collected_today)} (
                            {account.transactions_today}{' '}
                            {account.transactions_today === 1
                              ? 'transaction'
                              : 'transactions'}
                            )
                          </p>
                        )}
                      </td>

                      <td className="px-5 py-4 text-right font-medium text-slate-300 whitespace-nowrap">
                        {formatINR(account.daily_collection_amount)}/day
                      </td>

                      {/* Payment Amount / Collected / Leave info */}
                      <td className="px-5 py-4">
                        {isCollectedReadOnly ? (
                          <div>
                            <p className="font-semibold text-emerald-400">
                              {formatINR(account.collected_today)}
                            </p>
                            <p className="mt-0.5 text-xs text-slate-400">
                              {account.transactions_today}{' '}
                              {account.transactions_today === 1
                                ? 'transaction'
                                : 'transactions'}
                            </p>
                          </div>
                        ) : isExistingLeave ? (
                          <p className="text-xs text-slate-400">
                            {account.leave_reason || 'Marked as Leave'}
                          </p>
                        ) : isStagedLeave ? (
                          <p className="text-xs text-amber-200">
                            {draft.leaveReason
                              ? `Leave: ${draft.leaveReason}`
                              : 'Marked for Leave'}
                          </p>
                        ) : validation.fullyRepaid || isRowFullyRepaid ? (
                          <p className="text-xs text-slate-500">
                            Balance ₹0 remaining
                          </p>
                        ) : (
                          <div className="max-w-[180px]">
                            <div className="relative">
                              <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-slate-400">
                                ₹
                              </span>
                              <input
                                type="text"
                                inputMode="decimal"
                                value={draft.amountInput ?? ''}
                                onFocus={() =>
                                  updateDraft(account.account_id, {
                                    amountFocused: true,
                                  })
                                }
                                onBlur={() =>
                                  updateDraft(account.account_id, {
                                    amountFocused: false,
                                    amountTouched: true,
                                  })
                                }
                                onChange={(event) =>
                                  updateDraft(account.account_id, {
                                    amountInput: event.target.value,
                                  })
                                }
                                className={`w-full rounded-xl border bg-slate-950/70 pl-7 pr-3 py-2 text-sm text-white focus:outline-none ${
                                  validation.inlineError && !validation.needsMethod
                                    ? 'border-rose-500/70 focus:border-rose-400'
                                    : 'border-slate-700 focus:border-emerald-500'
                                }`}
                                aria-label={`Payment amount for ${accountDisplayName}`}
                              />
                            </div>

                            {validation.inlineError && (
                              <div className="mt-1.5 flex items-center gap-2 text-xs text-rose-400">
                                <span>{validation.inlineError}</span>
                                {validation.needsMethod && (
                                  <button
                                    type="button"
                                    onClick={() => handleResetRowAmount(account)}
                                    className="shrink-0 font-semibold text-slate-300 underline hover:text-white"
                                  >
                                    Reset
                                  </button>
                                )}
                              </div>
                            )}
                          </div>
                        )}
                      </td>

                      {/* Method */}
                      <td className="px-5 py-4">
                        {isCollectedReadOnly ? (
                          <span className="text-xs text-slate-500">
                            Recorded
                          </span>
                        ) : isExistingLeave ||
                          isStagedLeave ||
                          validation.fullyRepaid ||
                          isRowFullyRepaid ? (
                          <span className="text-slate-600">—</span>
                        ) : (
                          <select
                            value={draft.paymentMethod || ''}
                            onChange={(event) =>
                              updateDraft(account.account_id, {
                                paymentMethod: event.target.value,
                                amountTouched: true,
                              })
                            }
                            className={`rounded-xl border bg-slate-950/70 px-3 py-2 text-sm focus:outline-none ${
                              draft.paymentMethod
                                ? 'border-emerald-500/50 text-white'
                                : validation.needsMethod && validation.inlineError
                                  ? 'border-amber-500/70 text-slate-300'
                                  : 'border-slate-700 text-slate-300'
                            } focus:border-emerald-500`}
                            aria-label={`Payment method for ${accountDisplayName}`}
                          >
                            <option value="">Select</option>
                            <option value="CASH">CASH</option>
                            <option value="UPI">GPay</option>
                          </select>
                        )}
                      </td>

                      {/* Action */}
                      <td className="px-5 py-4 text-right whitespace-nowrap">
                        {isCollectedReadOnly ? (
                          isRowFullyRepaid ? (
                            <span className="text-xs text-slate-500">
                              Balance ₹0
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() =>
                                handleOpenAdditionalPayment(account)
                              }
                              className="inline-flex items-center gap-1 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-400 transition hover:bg-emerald-500 hover:text-slate-950"
                            >
                              <Plus size={13} />
                              Add Payment
                            </button>
                          )
                        ) : isCollectedAddingPayment ? (
                          <button
                            type="button"
                            onClick={() =>
                              handleCancelAdditionalPayment(account)
                            }
                            className="rounded-xl border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
                          >
                            Cancel
                          </button>
                        ) : isExistingLeave ? (
                          <button
                            type="button"
                            onClick={() => setOverrideModalAccount(account)}
                            className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-400 transition hover:bg-emerald-500 hover:text-slate-950"
                          >
                            Record Payment Instead
                          </button>
                        ) : isStagedLeave ? (
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => setLeaveModalAccount(account)}
                              className="rounded-xl border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
                            >
                              Edit Reason
                            </button>
                            <button
                              type="button"
                              onClick={() => handleUndoLeave(account)}
                              className="inline-flex items-center gap-1 rounded-xl border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
                            >
                              <RotateCcw size={12} />
                              Undo
                            </button>
                          </div>
                        ) : draft.overrideConfirmed ? (
                          <button
                            type="button"
                            onClick={() => handleRevertOverride(account)}
                            className="rounded-xl border border-amber-500/30 px-3 py-1.5 text-xs font-semibold text-amber-300 transition hover:bg-amber-500/10"
                          >
                            Keep Leave
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setLeaveModalAccount(account)}
                            className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-1.5 text-xs font-semibold text-amber-300 transition hover:bg-amber-500 hover:text-slate-950"
                          >
                            Leave
                          </button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            </div>
          </div>

          {/* Mobile Compact Layout */}
          <div className="md:hidden space-y-3">
            {displayedAccounts.map((account) => {
              const draft = drafts[account.account_id] || {}
              const validation = getRowInlineValidation(account, draft)
              const accountDisplayName = formatAccountName(
                customerName,
                account.account_number,
              )
              const outstandingPaise = toPaise(account.outstanding_principal)
              const isRowFullyRepaid =
                outstandingPaise !== null && outstandingPaise <= 0n
              const isCollected = account.daily_status === 'COLLECTED'
              const isCollectedAddingPayment =
                isCollected && Boolean(draft.addPaymentOpen)
              const isCollectedReadOnly =
                isCollected && !isCollectedAddingPayment
              const isExistingLeave =
                account.daily_status === 'LEAVE' && !draft.overrideConfirmed
              const isStagedLeave =
                draft.actionMode === 'LEAVE' && account.daily_status === null

              return (
                <div
                  key={account.account_id}
                  className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-semibold text-white">
                        {accountDisplayName}
                      </span>
                      {isCollected && (
                        <CollectionStatusBadge status="COLLECTED" />
                      )}
                      {isExistingLeave && (
                        <CollectionStatusBadge status="LEAVE" />
                      )}
                      {isStagedLeave && (
                        <CollectionStatusBadge
                          status="LEAVE"
                          labelOverride="Leave Selected"
                        />
                      )}
                    </div>

                    <span className="text-xs font-medium text-slate-400">
                      {formatINR(account.daily_collection_amount)} / day
                    </span>
                  </div>

                  {isCollectedReadOnly ? (
                    <div className="space-y-2.5">
                      <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3.5 py-2.5 text-sm">
                        <span className="text-slate-300">Collected today</span>
                        <div className="text-right">
                          <span className="font-semibold text-emerald-400">
                            {formatINR(account.collected_today)}
                          </span>
                          <span className="block text-xs text-slate-400">
                            {account.transactions_today}{' '}
                            {account.transactions_today === 1
                              ? 'transaction'
                              : 'transactions'}
                          </span>
                        </div>
                      </div>

                      {isRowFullyRepaid ? (
                        <p className="text-xs text-slate-500">
                          Balance ₹0 remaining
                        </p>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleOpenAdditionalPayment(account)}
                          className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 py-2.5 text-xs font-semibold text-emerald-400 transition active:bg-emerald-500/20"
                        >
                          <Plus size={14} />
                          Add Payment
                        </button>
                      )}
                    </div>
                  ) : isExistingLeave ? (
                    <div className="space-y-2.5">
                      {account.leave_reason && (
                        <p className="text-xs text-slate-400">
                          Reason: {account.leave_reason}
                        </p>
                      )}
                      <button
                        type="button"
                        onClick={() => setOverrideModalAccount(account)}
                        className="w-full rounded-xl border border-emerald-500/30 bg-emerald-500/10 py-2.5 text-xs font-semibold text-emerald-400 transition active:bg-emerald-500/20"
                      >
                        Record Payment Instead
                      </button>
                    </div>
                  ) : isStagedLeave ? (
                    <div className="space-y-2.5">
                      <p className="text-xs text-amber-200">
                        {draft.leaveReason
                          ? `Leave: ${draft.leaveReason}`
                          : 'Marked for Leave'}
                      </p>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setLeaveModalAccount(account)}
                          className="flex-1 rounded-xl border border-slate-700 py-2 text-xs font-medium text-slate-200"
                        >
                          Edit Reason
                        </button>
                        <button
                          type="button"
                          onClick={() => handleUndoLeave(account)}
                          className="inline-flex flex-1 items-center justify-center gap-1 rounded-xl border border-slate-700 py-2 text-xs font-medium text-slate-200"
                        >
                          <RotateCcw size={12} />
                          Undo
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {isCollectedAddingPayment && (
                        <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-xs text-slate-300">
                          <span>Collected today</span>
                          <span className="font-medium text-emerald-400">
                            {formatINR(account.collected_today)} (
                            {account.transactions_today}{' '}
                            {account.transactions_today === 1
                              ? 'transaction'
                              : 'transactions'}
                            )
                          </span>
                        </div>
                      )}

                      {validation.fullyRepaid || isRowFullyRepaid ? (
                        <p className="text-xs text-slate-500">
                          Balance ₹0 remaining
                        </p>
                      ) : (
                        <>
                          <div>
                            <label className="mb-1 block text-xs text-slate-400">
                              Payment
                            </label>
                            <div className="relative">
                              <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-slate-400">
                                ₹
                              </span>
                              <input
                                type="text"
                                inputMode="decimal"
                                value={draft.amountInput ?? ''}
                                onFocus={() =>
                                  updateDraft(account.account_id, {
                                    amountFocused: true,
                                  })
                                }
                                onBlur={() =>
                                  updateDraft(account.account_id, {
                                    amountFocused: false,
                                    amountTouched: true,
                                  })
                                }
                                onChange={(event) =>
                                  updateDraft(account.account_id, {
                                    amountInput: event.target.value,
                                  })
                                }
                                className={`w-full rounded-xl border bg-slate-950/70 pl-7 pr-3 py-2.5 text-sm text-white focus:outline-none ${
                                  validation.inlineError && !validation.needsMethod
                                    ? 'border-rose-500/70'
                                    : 'border-slate-700 focus:border-emerald-500'
                                }`}
                              />
                            </div>
                          </div>

                          {validation.inlineError && (
                            <div className="flex items-center justify-between gap-2 text-xs text-rose-400">
                              <span>{validation.inlineError}</span>
                              {validation.needsMethod && (
                                <button
                                  type="button"
                                  onClick={() => handleResetRowAmount(account)}
                                  className="shrink-0 font-semibold text-slate-300 underline"
                                >
                                  Reset
                                </button>
                              )}
                            </div>
                          )}
                        </>
                      )}

                      <div className="flex items-center gap-2.5">
                        {!validation.fullyRepaid && !isRowFullyRepaid && (
                          <div className="flex-1">
                            <select
                              value={draft.paymentMethod || ''}
                              onChange={(event) =>
                                updateDraft(account.account_id, {
                                  paymentMethod: event.target.value,
                                  amountTouched: true,
                                })
                              }
                              className={`w-full rounded-xl border bg-slate-950/70 px-3 py-2.5 text-sm focus:outline-none ${
                                draft.paymentMethod
                                  ? 'border-emerald-500/50 text-white'
                                  : 'border-slate-700 text-slate-300'
                              }`}
                            >
                              <option value="">Method: Select</option>
                              <option value="CASH">CASH</option>
                              <option value="UPI">GPay</option>
                            </select>
                          </div>
                        )}

                        {isCollectedAddingPayment ? (
                          <button
                            type="button"
                            onClick={() =>
                              handleCancelAdditionalPayment(account)
                            }
                            className="rounded-xl border border-slate-700 px-4 py-2.5 text-xs font-medium text-slate-200"
                          >
                            Cancel
                          </button>
                        ) : draft.overrideConfirmed ? (
                          <button
                            type="button"
                            onClick={() => handleRevertOverride(account)}
                            className="rounded-xl border border-amber-500/30 px-4 py-2.5 text-xs font-semibold text-amber-300"
                          >
                            Keep Leave
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setLeaveModalAccount(account)}
                            className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs font-semibold text-amber-300"
                          >
                            Leave
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </>
      )}

      {/* Sticky Summary & Review Action Bar */}
      {!loading &&
        !error &&
        (displayedAccounts.length > 0 ||
          preparedSummary.preparedCount > 0 ||
          preparedSummary.hiddenErrorItems.length > 0) && (
          <div className="sticky bottom-3 z-10 rounded-2xl border border-slate-700 bg-slate-900/95 p-4 shadow-xl backdrop-blur-md space-y-3">
            {preparedSummary.hiddenErrorItems.length > 0 && (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                <div className="flex items-start gap-2">
                  <AlertCircle
                    size={15}
                    className="mt-0.5 shrink-0 text-rose-400"
                  />
                  <span>
                    Validation error on hidden account
                    {preparedSummary.hiddenErrorItems.length === 1 ? '' : 's'}:{' '}
                    {preparedSummary.hiddenErrorItems
                      .map(
                        (item) =>
                          `${formatAccountName(
                            customerName,
                            item.account.account_number,
                          )} (${item.error})`,
                      )
                      .join(' · ')}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => setShowAllAccounts(true)}
                  className="shrink-0 self-end sm:self-center rounded-lg border border-rose-400/40 px-2.5 py-1 font-semibold text-rose-100 transition hover:bg-rose-500/20"
                >
                  Show all accounts
                </button>
              </div>
            )}

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                {preparedSummary.preparedCount > 0 ? (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-white">
                        Total Payment:{' '}
                        <span className="text-emerald-400">
                          {formatPaiseAsINR(preparedSummary.totalPaymentPaise)}
                        </span>
                      </p>
                      <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] font-semibold text-slate-200">
                        {preparedSummary.preparedCount} prepared across all
                        accounts
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-400">
                      {preparedSummary.paymentItems.length} payment
                      {preparedSummary.paymentItems.length === 1 ? '' : 's'}
                      {preparedSummary.leaveItems.length > 0
                        ? ` · ${preparedSummary.leaveItems.length} leave${
                            preparedSummary.leaveItems.length === 1 ? '' : 's'
                          }`
                        : ''}
                      {preparedSummary.hiddenPreparedCount > 0 && (
                        <span className="text-sky-300">
                          {' '}
                          · {preparedSummary.hiddenPreparedCount} on hidden
                          account
                          {preparedSummary.hiddenPreparedCount === 1 ? '' : 's'}
                        </span>
                      )}
                    </p>
                  </>
                ) : (
                  <p className="text-xs sm:text-sm text-slate-400">
                    Select Cash or GPay on an account, or mark Leave to continue.
                  </p>
                )}
              </div>

              <button
                type="button"
                disabled={
                  preparedSummary.preparedCount === 0 ||
                  preparedSummary.hasValidationErrors ||
                  submitting ||
                  refreshingCustomer ||
                  submittingCustomerLeave
                }
                onClick={handleOpenReview}
                className="w-full sm:w-auto rounded-xl bg-emerald-500 px-6 py-3 sm:py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
              >
                Review &amp; Submit
              </button>
            </div>
          </div>
        )}

      {/* Mark Customer Leave Dialog */}
      {customerLeaveModalOpen && (
        <CustomerLeaveModal
          customerName={customerName}
          collectionDate={collectionDate}
          unmarkedCount={customerAccountCounts.unmarkedCount}
          collectedCount={customerAccountCounts.collectedCount}
          existingLeaveCount={customerAccountCounts.existingLeaveCount}
          draftConflicts={customerLeaveDraftConflicts}
          submitting={submittingCustomerLeave}
          submitError={customerLeaveError}
          submitConflict={customerLeaveConflict}
          refreshingCustomer={refreshingCustomer}
          onClearDrafts={handleClearWorkspaceDrafts}
          onRefreshCustomerData={() =>
            handleRefreshCustomerData({ keepCustomerLeaveOpen: true })
          }
          onConfirm={handleConfirmCustomerLeave}
          onClose={() => {
            if (!submittingCustomerLeave && !refreshingCustomer) {
              setCustomerLeaveModalOpen(false)
            }
          }}
        />
      )}

      {/* Mark Account as Leave Dialog */}
      {leaveModalAccount && (
        <LeaveMarkModal
          account={leaveModalAccount}
          customerName={customerName}
          collectionDate={collectionDate}
          initialReason={
            drafts[leaveModalAccount.account_id]?.leaveReason || ''
          }
          onConfirm={handleConfirmLeave}
          onClose={() => setLeaveModalAccount(null)}
        />
      )}

      {/* Complete Customer Collection Modal */}
      {completeCollectionModalOpen && (
        <CompleteCollectionModal
          customerName={customerName}
          collectionDate={collectionDate}
          eligibleAccounts={eligibleCompleteCollectionAccounts}
          collectedCount={customerAccountCounts.collectedCount}
          leaveCount={customerAccountCounts.existingLeaveCount}
          submitting={submittingCompleteCollection}
          submitError={completeCollectionError}
          submitConflict={completeCollectionConflict}
          refreshingCustomer={refreshingCustomer}
          onRefreshCustomerData={() => handleRefreshCustomerData()}
          onPaymentMethodChange={() => {
            setCompleteCollectionError('')
            setCompleteCollectionConflict(false)
          }}
          onConfirm={handleConfirmCompleteCollection}
          onClose={() => {
            if (!submittingCompleteCollection && !refreshingCustomer) {
              setCompleteCollectionError('')
              setCompleteCollectionConflict(false)
              setCompleteCollectionModalOpen(false)
            }
          }}
        />
      )}

      {/* Override Existing Leave Dialog */}
      {overrideModalAccount && (
        <LeaveOverrideModal
          account={overrideModalAccount}
          customerName={customerName}
          collectionDate={collectionDate}
          onConfirm={handleConfirmOverride}
          onClose={() => setOverrideModalAccount(null)}
        />
      )}

      {/* Final Review & Submit Modal */}
      {reviewOpen && (
        <CollectionReviewModal
          customerName={customerName}
          collectionDate={collectionDate}
          paymentItems={preparedSummary.paymentItems}
          leaveItems={preparedSummary.leaveItems}
          totalPaymentPaise={preparedSummary.totalPaymentPaise}
          submitting={submitting}
          submitError={submitError}
          submitConflict={submitConflict}
          refreshingCustomer={refreshingCustomer}
          refreshCustomerError={refreshCustomerError}
          onRefreshCustomerData={() => handleRefreshCustomerData()}
          onBackToEdit={() => {
            if (!submitting && !refreshingCustomer) {
              setSubmitError('')
              setReviewOpen(false)
            }
          }}
          onConfirmSubmit={handleConfirmSubmit}
          onClose={() => {
            if (!submitting && !refreshingCustomer) {
              setSubmitError('')
              setReviewOpen(false)
            }
          }}
        />
      )}
    </div>
  )
}
