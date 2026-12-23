export const getTodayDate = () => {
  const today = new Date()
  const year = today.getFullYear()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')

  return `${year}-${month}-${day}`
}

const parseLocalDate = (dateValue) => {
  if (!dateValue) return null

  if (typeof dateValue === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateValue)) {
    const [year, month, day] = dateValue.split('-').map(Number)
    const localDate = new Date(year, month - 1, day)
    return Number.isNaN(localDate.getTime()) ? null : localDate
  }

  const parsed = new Date(dateValue)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

export const formatLongDate = (dateValue) => {
  const date = parseLocalDate(dateValue)
  if (!date) return '—'

  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

export const formatShortDate = (dateValue) => {
  const date = parseLocalDate(dateValue)
  if (!date) return '—'

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export const formatDateTime = (value) => {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return '—'
  }

  const parsed =
    typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value.trim())
      ? parseLocalDate(value.trim())
      : new Date(value)

  if (!parsed || Number.isNaN(parsed.getTime())) {
    return '—'
  }

  return parsed.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export const formatAccountName = (customerName, accountNumber) => {
  const safeName = String(customerName || '').trim() || 'Unknown customer'
  return accountNumber !== null &&
    accountNumber !== undefined &&
    accountNumber !== ''
    ? `${safeName} #${accountNumber}`
    : safeName
}

export const formatINR = (value) => {
  if (value === null || value === undefined || value === '') {
    return '—'
  }

  const numericValue = Number(value)
  if (!Number.isFinite(numericValue)) {
    return '—'
  }

  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(numericValue)
}

export const toPaise = (rawValue) => {
  if (rawValue === null || rawValue === undefined) {
    return null
  }

  const trimmed = String(rawValue).trim()
  if (!trimmed || !/^\d+(\.\d{1,2})?$/.test(trimmed)) {
    return null
  }

  const [wholePart, fracPart = ''] = trimmed.split('.')
  if (wholePart.length > 10) {
    return null
  }

  try {
    return BigInt(wholePart) * 100n + BigInt(fracPart.padEnd(2, '0'))
  } catch {
    return null
  }
}

export const formatPaiseToDecimalString = (paise) => {
  const safePaise = typeof paise === 'bigint' ? paise : 0n
  const whole = safePaise / 100n
  const frac = (safePaise % 100n).toString().padStart(2, '0')
  return `${whole.toString()}.${frac}`
}

export const formatPaiseAsINR = (paise) => {
  if (typeof paise !== 'bigint') {
    return '—'
  }
  return formatINR(Number(paise) / 100)
}

export const formatAmountForInput = (value) => {
  const paise = toPaise(value)
  if (paise === null) return ''
  const whole = paise / 100n
  const frac = paise % 100n
  return frac === 0n ? whole.toString() : `${whole.toString()}.${frac.toString().padStart(2, '0')}`
}

export const validatePaymentEntry = (
  rawAmount,
  dailyCollectionAmount,
  outstandingPrincipal,
) => {
  const trimmed = String(rawAmount ?? '').trim()

  if (!trimmed) {
    return {
      valid: false,
      error: 'Enter a payment amount.',
      amountPaise: null,
    }
  }

  const amountPaise = toPaise(trimmed)
  if (amountPaise === null || amountPaise <= 0n) {
    return {
      valid: false,
      error: 'Enter a valid positive amount.',
      amountPaise: null,
    }
  }

  const dailyPaise = toPaise(dailyCollectionAmount)
  if (dailyPaise !== null && dailyPaise > 0n && amountPaise % dailyPaise !== 0n) {
    return {
      valid: false,
      error: `Amount must be a multiple of ${formatINR(dailyCollectionAmount)}.`,
      amountPaise,
    }
  }

  const outstandingPaise = toPaise(outstandingPrincipal)
  if (outstandingPaise !== null && amountPaise > outstandingPaise) {
    return {
      valid: false,
      error:
        outstandingPaise <= 0n
          ? 'No balance remaining on this account.'
          : 'Amount cannot exceed the remaining loan balance.',
      amountPaise,
    }
  }

  return {
    valid: true,
    error: '',
    amountPaise,
  }
}

export const createIdempotencyKey = () => {
  if (
    typeof globalThis.crypto !== 'undefined' &&
    typeof globalThis.crypto.randomUUID === 'function'
  ) {
    return globalThis.crypto.randomUUID()
  }

  // Fallback RFC4122 v4 UUID generator
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const rand = Math.floor(Math.random() * 16)
    const value = char === 'x' ? rand : (rand & 0x3) | 0x8
    return value.toString(16)
  })
}

export const buildSubmissionFingerprint = (payload) => {
  const normalizedPayments = [...(payload.payments || [])]
    .map((item) => ({
      loan_cycle_id: String(item.loan_cycle_id),
      amount: String(item.amount),
      payment_method: String(item.payment_method),
    }))
    .sort((a, b) =>
      `${a.loan_cycle_id}:${a.amount}:${a.payment_method}`.localeCompare(
        `${b.loan_cycle_id}:${b.amount}:${b.payment_method}`,
      ),
    )

  const normalizedLeaves = [...(payload.leave_actions || [])]
    .map((item) => ({
      account_id: String(item.account_id),
      reason: item.reason ? String(item.reason).trim() : null,
    }))
    .sort((a, b) =>
      `${a.account_id}:${a.reason || ''}`.localeCompare(
        `${b.account_id}:${b.reason || ''}`,
      ),
    )

  return JSON.stringify({
    customer_id: String(payload.customer_id),
    collection_date: String(payload.collection_date),
    confirm_leave_override: Boolean(payload.confirm_leave_override),
    payments: normalizedPayments,
    leave_actions: normalizedLeaves,
  })
}

const cleanValidationMessage = (msg = '') =>
  String(msg).replace(/^Value error,\s*/i, '').trim()

export const getCollectionErrorMessage = (
  error,
  fallbackMessage = '',
) => {
  if (!error) {
    return fallbackMessage || 'Something went wrong. Please try again.'
  }

  if (!error.response) {
    if (error.code === 'ECONNABORTED') {
      return 'Request timed out. You can safely retry to confirm or record the collection.'
    }
    return 'Unable to reach the server. Please check your connection and try again.'
  }

  const { status, data } = error.response
  const detail = data?.detail

  if (status === 401) {
    return 'Your session has expired. Please sign in again.'
  }

  if (status === 403) {
    return 'You do not have permission to record this collection.'
  }

  if (status === 404) {
    return typeof detail === 'string' && detail
      ? detail
      : 'Customer or account details could not be found.'
  }

  if (status === 409) {
    return typeof detail === 'string' && detail
      ? detail
      : 'This submission conflicts with the current collection status. Please refresh and review.'
  }

  if (status === 422) {
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((item) => cleanValidationMessage(item?.msg || ''))
        .filter(Boolean)
        .join(' ')
    }
    if (typeof detail === 'string' && detail) {
      return cleanValidationMessage(detail)
    }
    return 'Please review the entered collection details and try again.'
  }

  if (status === 400) {
    return typeof detail === 'string' && detail
      ? detail
      : 'Invalid collection request. Please verify the date and entries.'
  }

  if (status >= 500) {
    return (
      fallbackMessage ||
      'A server error occurred while recording the collection. Please try again.'
    )
  }

  if (typeof detail === 'string' && detail) {
    return detail
  }

  return (
    data?.message ||
    fallbackMessage ||
    'Unable to complete the request. Please try again.'
  )
}

export const reconcileRefreshedAccounts = (
  prevAccounts = [],
  nextAccounts = [],
  existingDrafts = {},
  customerName = '',
) => {
  const prevMap = new Map(
    prevAccounts.map((account) => [account.account_id, account]),
  )
  const nextMap = new Map(
    nextAccounts.map((account) => [account.account_id, account]),
  )

  const nextDrafts = {}
  const notices = []

  for (const nextAccount of nextAccounts) {
    const prevAccount = prevMap.get(nextAccount.account_id)
    const prevDraft = existingDrafts[nextAccount.account_id]

    if (!prevDraft) {
      nextDrafts[nextAccount.account_id] = {
        amountInput: formatAmountForInput(nextAccount.daily_collection_amount),
        paymentMethod: '',
        actionMode: 'NONE',
        leaveReason: '',
        addPaymentOpen: false,
        overrideConfirmed: false,
        amountFocused: false,
        amountTouched: false,
      }
      continue
    }

    const revertedFromLeave =
      prevAccount?.daily_status === 'LEAVE' && nextAccount.daily_status === null

    const newlyCollected =
      prevAccount?.daily_status !== 'COLLECTED' &&
      nextAccount.daily_status === 'COLLECTED'

    const fullyRepaid =
      toPaise(nextAccount.outstanding_principal) !== null &&
      toPaise(nextAccount.outstanding_principal) <= 0n

    nextDrafts[nextAccount.account_id] = {
      ...prevDraft,
      overrideConfirmed: revertedFromLeave ? false : prevDraft.overrideConfirmed,
      addPaymentOpen:
        newlyCollected || fullyRepaid ? false : Boolean(prevDraft.addPaymentOpen),
    }
  }

  for (const prevAccount of prevAccounts) {
    const prevDraft = existingDrafts[prevAccount.account_id]
    const hasStagedLeave = prevDraft?.actionMode === 'LEAVE'
    const hasStagedPayment =
      prevDraft?.paymentMethod === 'CASH' || prevDraft?.paymentMethod === 'UPI'
    const defaultStr = formatAmountForInput(prevAccount.daily_collection_amount)
    const hasModifiedAmount =
      Boolean(prevDraft) &&
      String(prevDraft.amountInput ?? '').trim() !== defaultStr &&
      (Boolean(prevDraft.amountTouched) || prevDraft.paymentMethod !== '')
    const hasLocalEntry =
      hasStagedLeave ||
      hasStagedPayment ||
      hasModifiedAmount ||
      Boolean(prevDraft?.addPaymentOpen)

    const nextAccount = nextMap.get(prevAccount.account_id)

    if (!nextAccount) {
      notices.push(
        `${formatAccountName(
          customerName,
          prevAccount.account_number,
        )} is no longer eligible for collection on this date.${
          hasLocalEntry ? ' Your local entry cannot be submitted.' : ''
        }`,
      )
      continue
    }

    const label = formatAccountName(customerName, nextAccount.account_number)

    if (
      prevAccount.daily_status !== 'COLLECTED' &&
      nextAccount.daily_status === 'COLLECTED'
    ) {
      if (hasStagedPayment) {
        notices.push(
          `${label} is now Collected on the server (${formatINR(
            nextAccount.collected_today,
          )} recorded). Your staged ${prevDraft.paymentMethod} entry is preserved in draft state; click "+ Add Payment" if you want to record an additional payment.`,
        )
      } else if (hasStagedLeave) {
        notices.push(
          `${label} is now Collected on the server (${formatINR(
            nextAccount.collected_today,
          )} recorded). Your staged Leave cannot replace a collected record and was excluded.`,
        )
      } else {
        notices.push(
          `${label} is now marked Collected on the server (${formatINR(
            nextAccount.collected_today,
          )} recorded).`,
        )
      }
      continue
    }

    if (
      prevAccount.daily_status !== 'LEAVE' &&
      nextAccount.daily_status === 'LEAVE'
    ) {
      if (hasStagedPayment || hasModifiedAmount) {
        notices.push(
          `${label} was marked as Leave on the server. Your ${
            hasStagedPayment
              ? `${prevDraft.paymentMethod} payment draft`
              : 'edited payment amount'
          } is preserved — click "Record Payment Instead" to override Leave and restore it.`,
        )
      } else if (hasStagedLeave) {
        notices.push(
          `${label} is already marked as Leave on the server${
            nextAccount.leave_reason ? ` (${nextAccount.leave_reason})` : ''
          }.`,
        )
      } else {
        notices.push(`${label} was marked as Leave on the server.`)
      }
      continue
    }

    if (
      prevAccount.daily_status === 'LEAVE' &&
      nextAccount.daily_status === null
    ) {
      notices.push(
        `Leave status on ${label} was removed on the server; the account is now unmarked${
          hasLocalEntry ? ' and your draft values were preserved' : ''
        }.`,
      )
      continue
    }

    const prevOutstanding = toPaise(prevAccount.outstanding_principal)
    const nextOutstanding = toPaise(nextAccount.outstanding_principal)

    if (
      prevOutstanding !== null &&
      nextOutstanding !== null &&
      nextOutstanding < prevOutstanding &&
      (hasStagedPayment || hasModifiedAmount || prevDraft?.addPaymentOpen)
    ) {
      const check = validatePaymentEntry(
        prevDraft.amountInput,
        nextAccount.daily_collection_amount,
        nextAccount.outstanding_principal,
      )
      if (!check.valid || nextOutstanding <= 0n) {
        notices.push(
          `${label} remaining balance updated on the server. Please review your preserved payment amount (${
            check.error || 'no balance remaining'
          }).`,
        )
      } else {
        notices.push(
          `${label} remaining balance updated on the server; your preserved entry remains valid.`,
        )
      }
    }
  }

  return {
    nextDrafts,
    notices,
  }
}

export const getCustomerLeaveDraftConflicts = (
  accounts = [],
  drafts = {},
  customerName = '',
) => {
  const conflicts = []

  for (const account of accounts) {
    const draft = drafts[account.account_id]
    if (!draft) continue

    const accountName = formatAccountName(customerName, account.account_number)
    const defaultStr = formatAmountForInput(account.daily_collection_amount)
    const trimmed = String(draft.amountInput ?? '').trim()
    const hasPaymentMethod =
      draft.paymentMethod === 'CASH' || draft.paymentMethod === 'UPI'

    if (account.daily_status !== 'COLLECTED' && draft.actionMode === 'LEAVE') {
      conflicts.push({
        accountId: account.account_id,
        accountName,
        description: draft.leaveReason
          ? `Account-level Leave draft (${draft.leaveReason})`
          : 'Account-level Leave draft',
      })
      continue
    }

    if (hasPaymentMethod) {
      conflicts.push({
        accountId: account.account_id,
        accountName,
        description:
          account.daily_status === 'COLLECTED'
            ? `Additional ${draft.paymentMethod} payment draft (${formatINR(
                trimmed || defaultStr,
              )})`
            : `Staged ${draft.paymentMethod} payment draft (${formatINR(
                trimmed || defaultStr,
              )})`,
      })
      continue
    }

    if (draft.addPaymentOpen) {
      conflicts.push({
        accountId: account.account_id,
        accountName,
        description: 'Unsaved additional payment form open',
      })
      continue
    }

    if (draft.overrideConfirmed) {
      conflicts.push({
        accountId: account.account_id,
        accountName,
        description: 'Leave override payment mode active',
      })
      continue
    }

    if (trimmed !== defaultStr && draft.amountTouched) {
      conflicts.push({
        accountId: account.account_id,
        accountName,
        description: 'Edited payment amount',
      })
    }
  }

  return conflicts
}

const lookupHistoryItem = (itemsById, id) => {
  if (!id || !itemsById) return null
  const key = String(id)
  if (itemsById instanceof Map) {
    return itemsById.get(key) || itemsById.get(id) || null
  }
  return Object.prototype.hasOwnProperty.call(itemsById, key)
    ? itemsById[key]
    : null
}

const copyCorrectionDetail = (detail) =>
  detail
    ? {
        correction_id: detail.correction_id,
        original_transaction_id: detail.original_transaction_id,
        replacement_transaction_id: detail.replacement_transaction_id,
        reason: detail.reason,
        corrected_by: detail.corrected_by,
        corrected_by_name: detail.corrected_by_name,
        corrected_at: detail.corrected_at,
      }
    : null

export const buildCorrectionChain = (transactionId, itemsById) => {
  const targetId =
    transactionId !== null && transactionId !== undefined
      ? String(transactionId)
      : null
  const startItem = lookupHistoryItem(itemsById, targetId)

  if (!targetId || !startItem) {
    return {
      targetTransactionId: targetId,
      nodes: [],
      steps: [],
      missingPredecessorId: null,
      missingSuccessorId: null,
      hasCycle: false,
      isComplete: false,
      isCorrected: false,
      totalHops: 0,
    }
  }

  const startId = String(startItem.transaction_id)
  const visited = new Set([startId])

  const backwardNodes = []
  const backwardSteps = []
  let missingPredecessorId = null
  let hasCycle = false

  let cursor = startItem
  while (cursor?.correction_as_replacement?.original_transaction_id) {
    const link = copyCorrectionDetail(cursor.correction_as_replacement)
    const prevId = String(link.original_transaction_id)

    if (visited.has(prevId)) {
      hasCycle = true
      break
    }

    backwardSteps.push(link)
    const prevItem = lookupHistoryItem(itemsById, prevId)
    if (!prevItem) {
      missingPredecessorId = prevId
      break
    }

    visited.add(prevId)
    backwardNodes.push(prevItem)
    cursor = prevItem
  }

  const forwardNodes = []
  const forwardSteps = []
  let missingSuccessorId = null

  cursor = startItem
  while (cursor?.correction_as_original?.replacement_transaction_id) {
    const link = copyCorrectionDetail(cursor.correction_as_original)
    const nextId = String(link.replacement_transaction_id)

    if (visited.has(nextId)) {
      hasCycle = true
      break
    }

    forwardSteps.push(link)
    const nextItem = lookupHistoryItem(itemsById, nextId)
    if (!nextItem) {
      missingSuccessorId = nextId
      break
    }

    visited.add(nextId)
    forwardNodes.push(nextItem)
    cursor = nextItem
  }

  const orderedTransactions = [
    ...backwardNodes.reverse(),
    startItem,
    ...forwardNodes,
  ]
  const steps = [...backwardSteps.reverse(), ...forwardSteps]

  const isCorrected =
    orderedTransactions.length > 1 ||
    Boolean(startItem.correction_as_original) ||
    Boolean(startItem.correction_as_replacement)

  const nodes = orderedTransactions.map((tx, index) => {
    let role = 'INTERMEDIATE'
    if (!isCorrected) {
      role = 'ORIGINAL'
    } else if (index === 0 && !missingPredecessorId && !hasCycle) {
      role = 'ORIGINAL'
    } else if (
      index === orderedTransactions.length - 1 &&
      !missingSuccessorId &&
      !hasCycle &&
      tx.correction_status === 'EFFECTIVE'
    ) {
      role = 'LATEST_EFFECTIVE'
    }

    return {
      transactionId: String(tx.transaction_id),
      role,
      isCurrent: String(tx.transaction_id) === startId,
      transaction: tx,
      correctionAsOriginal: copyCorrectionDetail(tx.correction_as_original),
      correctionAsReplacement: copyCorrectionDetail(
        tx.correction_as_replacement,
      ),
    }
  })

  return {
    targetTransactionId: startId,
    nodes,
    steps,
    missingPredecessorId,
    missingSuccessorId,
    hasCycle,
    isComplete: !missingPredecessorId && !missingSuccessorId && !hasCycle,
    isCorrected,
    totalHops: steps.length,
  }
}
