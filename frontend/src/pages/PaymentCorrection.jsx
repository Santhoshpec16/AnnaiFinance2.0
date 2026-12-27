import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  PenLine,
  RefreshCw,
  Wallet,
  X,
} from 'lucide-react'

import CollectionHistoryList from '../components/collections/CollectionHistoryList'
import HistoryCustomerSelector from '../components/collections/HistoryCustomerSelector'
import HistoryFilterBar from '../components/collections/HistoryFilterBar'
import PaymentCorrectionModal from '../components/collections/PaymentCorrectionModal'
import AppLayout from '../components/layout/AppLayout'
import { getAccountDetails, getCustomerAccounts } from '../api/accounts'
import {
  getAccountCollectionHistory,
  getCustomerCollectionHistory,
  getCustomerDailyCollection,
} from '../api/collections'
import { getCustomers } from '../api/customers'
import {
  formatAccountName,
  formatINR,
  formatLongDate,
  getCollectionErrorMessage,
} from '../utils/collections'
import {
  ALL_ACCOUNTS_SCOPE,
  ALL_PAYMENT_METHODS,
  applyAccountChange,
  applyCustomerChange,
  buildHistorySearchParams,
  createDefaultHistoryFilters,
  getHistoryQueryTarget,
  normalizeList,
  resolveAccountScopeFromUrl,
} from '../utils/collectionHistory'

function getDateRangeError(fromDate, toDate) {
  if (fromDate && toDate && fromDate > toDate) {
    return 'From date cannot be later than To date. Please adjust the collection date range.'
  }
  return ''
}

function AccountSummaryPanel({
  details,
  loading,
  error,
  dailySnapshot,
  onRetry,
}) {
  if (!loading && !error && !details) {
    return null
  }

  const summary = details?.financial_summary
  const currentCycle = details?.current_loan_cycle
  const latestHistorical =
    !summary && details?.loan_cycle_history?.length > 0
      ? details.loan_cycle_history[details.loan_cycle_history.length - 1]
      : null

  const activeAccountDisplay = details?.account
    ? formatAccountName(
        details?.customer?.full_name,
        details.account.account_number,
      )
    : 'Selected Account'

  const effectiveTotalCollected =
    summary?.total_collected ??
    latestHistorical?.financial_summary?.total_collected
  const effectiveOutstanding =
    summary?.outstanding_principal ??
    latestHistorical?.financial_summary?.outstanding_principal
  const effectiveLeaveDays =
    summary?.total_leave_days ??
    latestHistorical?.financial_summary?.total_leave_days
  const effectivePrincipal =
    summary?.principal_amount ??
    latestHistorical?.financial_summary?.principal_amount
  const cycleLabel = currentCycle
    ? `Cycle #${currentCycle.cycle_number} (${currentCycle.status})`
    : latestHistorical?.loan_cycle
      ? `Cycle #${latestHistorical.loan_cycle.cycle_number} (${latestHistorical.loan_cycle.status})`
      : null

  return (
    <section
      aria-label="Account financial summary"
      className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:p-5"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Financial Summary — {activeAccountDisplay}
          </h2>
          {cycleLabel && (
            <p className="text-xs text-slate-400">
              {cycleLabel} · Account {details?.account?.status}
            </p>
          )}
        </div>

        {dailySnapshot && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-slate-300">
              {formatLongDate(dailySnapshot.collectionDate)}:{' '}
              <span
                className={`font-semibold ${
                  dailySnapshot.dailyStatus === 'LEAVE'
                    ? 'text-amber-300'
                    : dailySnapshot.dailyStatus === 'COLLECTED'
                      ? 'text-emerald-300'
                      : 'text-slate-300'
                }`}
              >
                {dailySnapshot.dailyStatus || 'UNMARKED'}
              </span>
            </span>
            <span className="rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-slate-300">
              Day Collected:{' '}
              <span className="font-semibold text-white">
                {formatINR(dailySnapshot.collectedToday)}
              </span>
            </span>
          </div>
        )}
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <RefreshCw size={14} className="animate-spin text-emerald-400" />
          <span>Refreshing financial summary...</span>
        </div>
      ) : error ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-rose-300">
          <span>{error}</span>
          <button
            type="button"
            onClick={onRetry}
            className="rounded-lg border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 font-medium text-rose-100 transition hover:bg-rose-500/25"
          >
            Retry
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <p className="text-[11px] text-slate-400">Principal</p>
            <p className="mt-0.5 text-sm font-semibold text-white">
              {formatINR(effectivePrincipal)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <p className="text-[11px] text-slate-400">Total Collected</p>
            <p className="mt-0.5 text-sm font-semibold text-emerald-300">
              {formatINR(effectiveTotalCollected)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <p className="text-[11px] text-slate-400">Outstanding Balance</p>
            <p className="mt-0.5 text-sm font-semibold text-amber-300">
              {formatINR(effectiveOutstanding)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5">
            <p className="text-[11px] text-slate-400">Total Leave Days</p>
            <p className="mt-0.5 text-sm font-semibold text-white">
              {effectiveLeaveDays ?? '—'}
            </p>
          </div>
        </div>
      )}
    </section>
  )
}

export default function PaymentCorrection() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  const initialCustomerId = String(searchParams.get('customerId') || '').trim()
  const initialAccountId = String(searchParams.get('accountId') || '').trim()
  const initialUrlParamsRef = useRef({
    customerId: initialCustomerId,
    accountId: initialAccountId,
  })
  const pendingUrlAccountRef = useRef(initialAccountId)
  const setSearchParamsRef = useRef(setSearchParams)

  useEffect(() => {
    setSearchParamsRef.current = setSearchParams
  }, [setSearchParams])

  const customersReqIdRef = useRef(0)
  const accountsReqIdRef = useRef(0)
  const historyReqIdRef = useRef(0)
  const accountDetailsReqIdRef = useRef(0)

  const [customers, setCustomers] = useState([])
  const [customersLoading, setCustomersLoading] = useState(true)
  const [customersError, setCustomersError] = useState('')
  const [customerSearch, setCustomerSearch] = useState('')

  const [accounts, setAccounts] = useState([])
  const [accountsLoading, setAccountsLoading] = useState(false)
  const [accountsError, setAccountsError] = useState('')

  const [urlCustomerError, setUrlCustomerError] = useState('')
  const [urlAccountError, setUrlAccountError] = useState('')

  const [filters, setFilters] = useState(() => createDefaultHistoryFilters())

  const [historyItems, setHistoryItems] = useState([])
  const [historyTotalCount, setHistoryTotalCount] = useState(0)
  const [historyLimit, setHistoryLimit] = useState(25)
  const [historyOffset, setHistoryOffset] = useState(0)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')

  const [accountDetails, setAccountDetails] = useState(null)
  const [accountDetailsLoading, setAccountDetailsLoading] = useState(false)
  const [accountDetailsError, setAccountDetailsError] = useState('')
  const [dailySnapshot, setDailySnapshot] = useState(null)

  const [activePaymentItem, setActivePaymentItem] = useState(null)
  const [successMessage, setSuccessMessage] = useState('')

  const selectedCustomer = useMemo(
    () =>
      customers.find(
        (customer) => String(customer.id) === String(filters.customerId),
      ) || null,
    [customers, filters.customerId],
  )

  const selectedAccount = useMemo(() => {
    if (!filters.accountId || filters.accountId === ALL_ACCOUNTS_SCOPE) {
      return null
    }
    return (
      accounts.find(
        (account) => String(account.id) === String(filters.accountId),
      ) || null
    )
  }, [accounts, filters.accountId])

  const queryTarget = useMemo(() => getHistoryQueryTarget(filters), [filters])

  const dateRangeError = useMemo(
    () => getDateRangeError(filters.from_date, filters.to_date),
    [filters.from_date, filters.to_date],
  )

  const loadAccountFinancialSummary = useCallback((accountId) => {
    const normalizedId = String(accountId || '').trim()
    if (!normalizedId || normalizedId === ALL_ACCOUNTS_SCOPE) {
      accountDetailsReqIdRef.current += 1
      setAccountDetails(null)
      setAccountDetailsLoading(false)
      setAccountDetailsError('')
      return Promise.resolve(null)
    }

    const requestId = ++accountDetailsReqIdRef.current
    setAccountDetailsLoading(true)
    setAccountDetailsError('')

    return getAccountDetails(normalizedId)
      .then((response) => {
        if (requestId !== accountDetailsReqIdRef.current) return null
        setAccountDetails(response)
        setAccountDetailsError('')
        return response
      })
      .catch((error) => {
        if (requestId !== accountDetailsReqIdRef.current) return null
        setAccountDetails(null)
        setAccountDetailsError(
          getCollectionErrorMessage(
            error,
            'Failed to load account financial summary.',
          ),
        )
        return null
      })
      .finally(() => {
        if (requestId === accountDetailsReqIdRef.current) {
          setAccountDetailsLoading(false)
        }
      })
  }, [])

  const fetchHistoryForFilters = useCallback((targetFilters) => {
    const target = getHistoryQueryTarget(targetFilters)
    if (
      !target ||
      getDateRangeError(targetFilters.from_date, targetFilters.to_date)
    ) {
      historyReqIdRef.current += 1
      setHistoryLoading(false)
      setHistoryError('')
      return Promise.resolve(null)
    }

    const requestId = ++historyReqIdRef.current
    setHistoryLoading(true)
    setHistoryError('')

    const requestParams = {
      from_date: targetFilters.from_date,
      to_date: targetFilters.to_date,
      payment_method: targetFilters.payment_method,
      limit: targetFilters.limit,
      offset: targetFilters.offset,
    }

    const apiCall =
      target.mode === 'CUSTOMER'
        ? getCustomerCollectionHistory(target.customerId, requestParams)
        : getAccountCollectionHistory(target.accountId, requestParams)

    return apiCall
      .then((response) => {
        if (requestId !== historyReqIdRef.current) return null
        const items = Array.isArray(response?.items) ? response.items : []
        setHistoryItems(items)
        setHistoryTotalCount(Number(response?.total_count) || 0)
        setHistoryLimit(Number(response?.limit) || targetFilters.limit || 25)
        setHistoryOffset(Number(response?.offset) || 0)
        setHistoryError('')
        return response
      })
      .catch((error) => {
        if (requestId !== historyReqIdRef.current) return null
        setHistoryItems([])
        setHistoryTotalCount(0)
        setHistoryError(
          getCollectionErrorMessage(
            error,
            'Failed to load collection history.',
          ),
        )
        return null
      })
      .finally(() => {
        if (requestId === historyReqIdRef.current) {
          setHistoryLoading(false)
        }
      })
  }, [])

  const loadAccountsForCustomer = useCallback(
    (customerId, requestedUrlAccountId = '') => {
      const normalizedId = String(customerId || '').trim()
      if (!normalizedId) {
        setAccounts([])
        setAccountsLoading(false)
        setAccountsError('')
        return Promise.resolve([])
      }

      const requestId = ++accountsReqIdRef.current
      setAccountsLoading(true)
      setAccountsError('')

      return getCustomerAccounts(normalizedId)
        .then((response) => {
          if (requestId !== accountsReqIdRef.current) return []
          const loadedAccounts = normalizeList(response, ['accounts', 'items'])
          setAccounts(loadedAccounts)

          if (requestedUrlAccountId) {
            pendingUrlAccountRef.current = ''
            const { accountId, invalidUrlAccountError } =
              resolveAccountScopeFromUrl(requestedUrlAccountId, loadedAccounts)
            setUrlAccountError(invalidUrlAccountError)

            const resolvedFilters = createDefaultHistoryFilters({
              customerId: normalizedId,
              accountId,
              offset: 0,
            })
            setFilters(resolvedFilters)
            setSearchParamsRef.current(buildHistorySearchParams(resolvedFilters), {
              replace: true,
            })
            fetchHistoryForFilters(resolvedFilters)
            if (accountId !== ALL_ACCOUNTS_SCOPE) {
              loadAccountFinancialSummary(accountId)
            }
          }

          return loadedAccounts
        })
        .catch((error) => {
          if (requestId !== accountsReqIdRef.current) return []
          setAccounts([])
          setAccountsError(
            getCollectionErrorMessage(
              error,
              'Failed to load customer accounts.',
            ),
          )
          if (requestedUrlAccountId) {
            setHistoryLoading(false)
            setFilters((prev) => ({
              ...prev,
              customerId: normalizedId,
              accountId: ALL_ACCOUNTS_SCOPE,
              offset: 0,
            }))
          }
          return []
        })
        .finally(() => {
          if (requestId === accountsReqIdRef.current) {
            setAccountsLoading(false)
          }
        })
    },
    [fetchHistoryForFilters, loadAccountFinancialSummary],
  )

  const loadCustomersList = useCallback(
    ({ applyInitialUrlSelection = false } = {}) => {
      const requestId = ++customersReqIdRef.current

      return getCustomers()
        .then((response) => {
          if (requestId !== customersReqIdRef.current) return
          const loadedCustomers = normalizeList(response, [
            'customers',
            'items',
          ])
          setCustomers(loadedCustomers)
          setCustomersError('')

          if (!applyInitialUrlSelection) {
            return
          }

          const { customerId: urlCustomerId, accountId: urlAccountId } =
            initialUrlParamsRef.current
          // Consume initial deep-link params once applied so subsequent scope updates cannot revert to them.
          initialUrlParamsRef.current = { customerId: '', accountId: '' }

          if (!urlCustomerId) {
            pendingUrlAccountRef.current = ''
            return
          }

          const matchedCustomer = loadedCustomers.find(
            (customer) => String(customer.id) === String(urlCustomerId),
          )

          if (!matchedCustomer) {
            pendingUrlAccountRef.current = ''
            setUrlCustomerError(
              'The customer specified in the URL was not found. Please select a customer below.',
            )
            setUrlAccountError('')
            setFilters(createDefaultHistoryFilters())
            return
          }

          setUrlCustomerError('')
          const initialFilters = applyCustomerChange(
            createDefaultHistoryFilters(),
            matchedCustomer.id,
          )
          setFilters(initialFilters)

          if (urlAccountId) {
            setHistoryLoading(true)
            loadAccountsForCustomer(matchedCustomer.id, urlAccountId)
          } else {
            pendingUrlAccountRef.current = ''
            loadAccountsForCustomer(matchedCustomer.id)
            fetchHistoryForFilters(initialFilters)
          }
        })
        .catch((error) => {
          if (requestId !== customersReqIdRef.current) return
          setCustomers([])
          setCustomersError(
            getCollectionErrorMessage(error, 'Failed to load customers.'),
          )
        })
        .finally(() => {
          if (requestId === customersReqIdRef.current) {
            setCustomersLoading(false)
          }
        })
    },
    [fetchHistoryForFilters, loadAccountsForCustomer],
  )

  useEffect(() => {
    loadCustomersList({ applyInitialUrlSelection: true })
  }, [loadCustomersList])

  function handleRetryCustomers() {
    setCustomersLoading(true)
    setCustomersError('')
    loadCustomersList({ applyInitialUrlSelection: !filters.customerId })
  }

  function handleSelectCustomer(nextCustomerId) {
    const normalizedId = String(nextCustomerId || '').trim()
    pendingUrlAccountRef.current = ''
    const nextFilters = applyCustomerChange(filters, normalizedId)
    setUrlCustomerError('')
    setUrlAccountError('')
    setSuccessMessage('')
    setDailySnapshot(null)
    setAccounts([])
    setHistoryItems([])
    setHistoryTotalCount(0)
    setHistoryOffset(0)
    setHistoryError('')
    setFilters(nextFilters)
    setSearchParams(buildHistorySearchParams(nextFilters))
    loadAccountFinancialSummary('')
    loadAccountsForCustomer(normalizedId)
    fetchHistoryForFilters(nextFilters)
  }

  function handleClearCustomer() {
    pendingUrlAccountRef.current = ''
    accountsReqIdRef.current += 1
    historyReqIdRef.current += 1
    const nextFilters = applyCustomerChange(filters, '')
    setUrlCustomerError('')
    setUrlAccountError('')
    setSuccessMessage('')
    setDailySnapshot(null)
    setAccounts([])
    setAccountsLoading(false)
    setAccountsError('')
    setHistoryItems([])
    setHistoryTotalCount(0)
    setHistoryOffset(0)
    setHistoryLoading(false)
    setHistoryError('')
    setFilters(nextFilters)
    setSearchParams({})
    loadAccountFinancialSummary('')
  }

  function handleRetryAccounts() {
    if (!filters.customerId) return
    if (pendingUrlAccountRef.current) {
      setHistoryLoading(true)
    }
    loadAccountsForCustomer(filters.customerId, pendingUrlAccountRef.current)
  }

  function handleSelectAccount(nextAccountId) {
    pendingUrlAccountRef.current = ''
    const normalizedNext =
      String(nextAccountId || '').trim() || ALL_ACCOUNTS_SCOPE
    if (normalizedNext === filters.accountId) {
      return
    }
    const nextFilters = applyAccountChange(filters, normalizedNext)
    setUrlAccountError('')
    setDailySnapshot(null)
    setHistoryItems([])
    setHistoryTotalCount(0)
    setHistoryOffset(0)
    setHistoryError('')
    setFilters(nextFilters)
    setSearchParams(buildHistorySearchParams(nextFilters))
    loadAccountFinancialSummary(normalizedNext)
    fetchHistoryForFilters(nextFilters)
  }

  function handleFromDateChange(value) {
    const nextFilters = {
      ...filters,
      from_date: value,
      offset: 0,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handleToDateChange(value) {
    const nextFilters = {
      ...filters,
      to_date: value,
      offset: 0,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handlePaymentMethodChange(value) {
    const nextFilters = {
      ...filters,
      payment_method: value || ALL_PAYMENT_METHODS,
      offset: 0,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handleClearFilters() {
    const nextFilters = {
      ...filters,
      from_date: '',
      to_date: '',
      payment_method: ALL_PAYMENT_METHODS,
      offset: 0,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handlePreviousPage() {
    const pageSize = historyLimit > 0 ? historyLimit : filters.limit
    const nextOffset = Math.max(0, filters.offset - pageSize)
    if (nextOffset === filters.offset) {
      return
    }
    const nextFilters = {
      ...filters,
      offset: nextOffset,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handleNextPage() {
    const pageSize = historyLimit > 0 ? historyLimit : filters.limit
    const nextOffset = filters.offset + pageSize
    if (nextOffset >= historyTotalCount) {
      return
    }
    const nextFilters = {
      ...filters,
      offset: nextOffset,
    }
    setFilters(nextFilters)
    fetchHistoryForFilters(nextFilters)
  }

  function handleRetryHistory() {
    fetchHistoryForFilters(filters)
  }

  async function handleCorrectionSuccess({
    mode,
    item,
    affectedCollectionDate,
    newAmount,
  }) {
    const accountLabel = formatAccountName(
      selectedCustomer?.full_name,
      item.account_number,
    )

    if (mode === 'LEAVE') {
      setSuccessMessage(
        `Converted ${formatINR(item.amount)} payment for ${accountLabel} on ${formatLongDate(
          item.collection_date,
        )} into Leave.`,
      )
    } else {
      setSuccessMessage(
        `Updated payment for ${accountLabel} to ${formatINR(newAmount)} on ${formatLongDate(
          affectedCollectionDate,
        )}.`,
      )
    }

    setActivePaymentItem(null)

    const targetAccountId =
      filters.accountId !== ALL_ACCOUNTS_SCOPE
        ? filters.accountId
        : item.account_id

    await Promise.all([
      fetchHistoryForFilters(filters),
      loadAccountsForCustomer(filters.customerId),
      loadAccountFinancialSummary(targetAccountId),
    ])

    if (filters.customerId && affectedCollectionDate) {
      try {
        const dailyData = await getCustomerDailyCollection(
          filters.customerId,
          affectedCollectionDate,
        )
        const dailyAccount = (dailyData?.accounts || []).find(
          (acc) => String(acc.account_id) === String(item.account_id),
        )
        if (dailyAccount) {
          setDailySnapshot({
            collectionDate: affectedCollectionDate,
            dailyStatus: dailyAccount.daily_status,
            collectedToday: dailyAccount.collected_today,
            leaveReason: dailyAccount.leave_reason,
          })
        } else {
          setDailySnapshot(null)
        }
      } catch {
        setDailySnapshot(null)
      }
    }
  }

  const scopeLabel = useMemo(() => {
    if (!selectedCustomer) {
      return 'No customer selected'
    }
    if (selectedAccount) {
      return formatAccountName(
        selectedCustomer.full_name,
        selectedAccount.account_number,
      )
    }
    return `All Accounts (${selectedCustomer.full_name})`
  }, [selectedAccount, selectedCustomer])

  const summaryAccountId =
    filters.accountId !== ALL_ACCOUNTS_SCOPE
      ? filters.accountId
      : accountDetails?.account?.id || ''

  return (
    <AppLayout>
      <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="text-slate-400 transition hover:text-white"
            >
              Dashboard
            </button>
            <span>/</span>
            <button
              type="button"
              onClick={() => navigate('/collections')}
              className="inline-flex items-center gap-1.5 text-slate-400 transition hover:text-white"
            >
              <Wallet size={14} />
              Collections
            </button>
            <span>/</span>
            <span className="text-emerald-400">Payment Correction</span>
          </div>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Payment Correction
          </h1>

          <p className="mt-1 text-sm text-slate-400">
            Select a final payment to correct its amount or convert it into
            Leave while preserving audit history.
          </p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/collections')}
          className="inline-flex items-center justify-center gap-2 self-start rounded-xl border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 sm:self-auto"
        >
          <ArrowLeft size={16} />
          Back to Collections
        </button>
      </div>

      {/* Success Notification */}
      {successMessage && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2
              size={18}
              className="mt-0.5 shrink-0 text-emerald-400"
            />
            <span>{successMessage}</span>
          </div>
          <button
            type="button"
            onClick={() => setSuccessMessage('')}
            aria-label="Dismiss message"
            className="rounded p-1 text-emerald-300/70 transition hover:text-emerald-100"
          >
            <X size={15} />
          </button>
        </div>
      )}

      {/* Customer & Account Scope Selectors */}
      <HistoryCustomerSelector
        customers={customers}
        customersLoading={customersLoading}
        customersError={customersError}
        onRetryCustomers={handleRetryCustomers}
        searchQuery={customerSearch}
        onSearchChange={setCustomerSearch}
        selectedCustomerId={filters.customerId}
        selectedCustomer={selectedCustomer}
        onSelectCustomer={handleSelectCustomer}
        onClearCustomer={handleClearCustomer}
        accounts={accounts}
        accountsLoading={accountsLoading}
        accountsError={accountsError}
        onRetryAccounts={handleRetryAccounts}
        selectedAccountId={filters.accountId}
        onSelectAccount={handleSelectAccount}
        urlCustomerError={urlCustomerError}
        urlAccountError={urlAccountError}
      />

      {!queryTarget ? (
        <section
          aria-label="Payment correction empty selection prompt"
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 sm:p-8"
        >
          <div className="mx-auto flex max-w-md flex-col items-center py-6 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-amber-500/15 text-amber-400">
              <PenLine size={24} />
            </div>
            <h2 className="text-base font-semibold text-white">
              Select a Customer to Review Payments
            </h2>
            <p className="mt-1.5 text-sm text-slate-400">
              Choose a customer above to inspect recorded payments and correct or
              convert payments to leave.
            </p>
          </div>
        </section>
      ) : (
        <div className="space-y-4">
          <AccountSummaryPanel
            details={accountDetails}
            loading={accountDetailsLoading}
            error={accountDetailsError}
            dailySnapshot={dailySnapshot}
            onRetry={() => loadAccountFinancialSummary(summaryAccountId)}
          />

          <HistoryFilterBar
            fromDate={filters.from_date}
            toDate={filters.to_date}
            paymentMethod={filters.payment_method}
            dateRangeError={dateRangeError}
            onFromDateChange={handleFromDateChange}
            onToDateChange={handleToDateChange}
            onPaymentMethodChange={handlePaymentMethodChange}
            onClearFilters={handleClearFilters}
          />

          <CollectionHistoryList
            items={historyItems}
            totalCount={historyTotalCount}
            limit={historyLimit}
            offset={historyOffset}
            loading={historyLoading}
            error={historyError}
            dateRangeError={dateRangeError}
            customerName={selectedCustomer?.full_name}
            scopeLabel={scopeLabel}
            onRetry={handleRetryHistory}
            onPreviousPage={handlePreviousPage}
            onNextPage={handleNextPage}
            onCorrectPayment={(item) => setActivePaymentItem(item)}
          />
        </div>
      )}

      {activePaymentItem && (
        <PaymentCorrectionModal
          item={activePaymentItem}
          customerName={selectedCustomer?.full_name}
          onSuccess={handleCorrectionSuccess}
          onClose={() => setActivePaymentItem(null)}
        />
      )}
      </div>
    </AppLayout>
  )
}
