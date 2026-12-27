import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, History, Wallet } from 'lucide-react'

import CollectionHistoryList from '../components/collections/CollectionHistoryList'
import HistoryCustomerSelector from '../components/collections/HistoryCustomerSelector'
import HistoryFilterBar from '../components/collections/HistoryFilterBar'
import AppLayout from '../components/layout/AppLayout'
import { getCustomerAccounts } from '../api/accounts'
import {
  getAccountCollectionHistory,
  getCustomerCollectionHistory,
} from '../api/collections'
import { getCustomers } from '../api/customers'
import { formatAccountName, getCollectionErrorMessage } from '../utils/collections'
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

export default function CollectionHistory() {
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

  const selectedCustomer = useMemo(
    () =>
      customers.find(
        (customer) => String(customer.id) === String(filters.customerId)
      ) || null,
    [customers, filters.customerId]
  )

  const selectedAccount = useMemo(() => {
    if (!filters.accountId || filters.accountId === ALL_ACCOUNTS_SCOPE) {
      return null
    }
    return (
      accounts.find(
        (account) => String(account.id) === String(filters.accountId)
      ) || null
    )
  }, [accounts, filters.accountId])

  const queryTarget = useMemo(() => getHistoryQueryTarget(filters), [filters])

  const dateRangeError = useMemo(
    () => getDateRangeError(filters.from_date, filters.to_date),
    [filters.from_date, filters.to_date]
  )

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
            'Failed to load collection history.'
          )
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
          }

          return loadedAccounts
        })
        .catch((error) => {
          if (requestId !== accountsReqIdRef.current) return []
          setAccounts([])
          setAccountsError(
            getCollectionErrorMessage(
              error,
              'Failed to load customer accounts.'
            )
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
    [fetchHistoryForFilters]
  )

  const loadCustomersList = useCallback(
    ({ applyInitialUrlSelection = false } = {}) => {
      const requestId = ++customersReqIdRef.current

      return getCustomers()
        .then((response) => {
          if (requestId !== customersReqIdRef.current) return
          const loadedCustomers = normalizeList(response, ['customers', 'items'])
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
            (customer) => String(customer.id) === String(urlCustomerId)
          )

          if (!matchedCustomer) {
            pendingUrlAccountRef.current = ''
            setUrlCustomerError(
              'The customer specified in the URL was not found. Please select a customer below.'
            )
            setUrlAccountError('')
            setFilters(createDefaultHistoryFilters())
            return
          }

          setUrlCustomerError('')
          const initialFilters = applyCustomerChange(
            createDefaultHistoryFilters(),
            matchedCustomer.id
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
            getCollectionErrorMessage(error, 'Failed to load customers.')
          )
        })
        .finally(() => {
          if (requestId === customersReqIdRef.current) {
            setCustomersLoading(false)
          }
        })
    },
    [fetchHistoryForFilters, loadAccountsForCustomer]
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
    setAccounts([])
    setHistoryItems([])
    setHistoryTotalCount(0)
    setHistoryOffset(0)
    setHistoryError('')
    setFilters(nextFilters)
    setSearchParams(buildHistorySearchParams(nextFilters))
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
    const normalizedNext = String(nextAccountId || '').trim() || ALL_ACCOUNTS_SCOPE
    if (normalizedNext === filters.accountId) {
      return
    }
    const nextFilters = applyAccountChange(filters, normalizedNext)
    setUrlAccountError('')
    setHistoryItems([])
    setHistoryTotalCount(0)
    setHistoryOffset(0)
    setHistoryError('')
    setFilters(nextFilters)
    setSearchParams(buildHistorySearchParams(nextFilters))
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

  const scopeLabel = useMemo(() => {
    if (!selectedCustomer) {
      return 'No customer selected'
    }
    if (selectedAccount) {
      return formatAccountName(
        selectedCustomer.full_name,
        selectedAccount.account_number
      )
    }
    return `All Accounts (${selectedCustomer.full_name})`
  }, [selectedAccount, selectedCustomer])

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
            <span className="text-emerald-400">Collection History</span>
          </div>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Collection History
          </h1>

          <p className="mt-1 text-sm text-slate-400">
            View customer and account payment history, transaction details and
            correction records.
          </p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/collections')}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 sm:self-auto"
        >
          <ArrowLeft size={16} />
          Back to Collections
        </button>
      </div>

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
          aria-label="Collection history empty selection prompt"
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 sm:p-8"
        >
          <div className="mx-auto flex max-w-md flex-col items-center py-6 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-800 text-slate-400">
              <History size={24} />
            </div>
            <h2 className="text-base font-semibold text-white">
              Select a Customer to View History
            </h2>
            <p className="mt-1.5 text-sm text-slate-400">
              Choose a customer above to inspect collection transactions across
              all their accounts or for an individual account.
            </p>
          </div>
        </section>
      ) : (
        <div className="space-y-4">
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
          />
        </div>
      )}
      </div>
    </AppLayout>
  )
}
