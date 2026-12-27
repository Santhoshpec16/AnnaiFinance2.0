import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Wallet,
  X,
} from 'lucide-react'

import {
  getCustomerDailyCollection,
  getDailyCollectionList,
} from '../api/collections'
import DailyCustomerList from '../components/collections/DailyCustomerList'
import DailyCustomerWorkspace from '../components/collections/DailyCustomerWorkspace'
import AppLayout from '../components/layout/AppLayout'
import {
  formatINR,
  getCollectionErrorMessage,
  getTodayDate,
} from '../utils/collections'

const FUTURE_DATE_ERROR =
  'Future collection dates are not allowed. Please select today or an earlier date.'

export default function DailyCollection() {
  const navigate = useNavigate()
  const todayDate = getTodayDate()

  const [collectionDate, setCollectionDate] = useState(todayDate)
  const [dateError, setDateError] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [searchQuery, setSearchQuery] = useState('')

  const [customers, setCustomers] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [listRefreshing, setListRefreshing] = useState(false)
  const [listError, setListError] = useState('')

  const [selectedCustomer, setSelectedCustomer] = useState(null)
  const [customerData, setCustomerData] = useState(null)
  const [workspaceVersion, setWorkspaceVersion] = useState(0)
  const [workspaceLoading, setWorkspaceLoading] = useState(false)
  const [workspaceError, setWorkspaceError] = useState('')

  const [successMessage, setSuccessMessage] = useState('')
  const [refreshWarning, setRefreshWarning] = useState('')

  const listRequestIdRef = useRef(0)
  const workspaceRequestIdRef = useRef(0)

  const loadCustomers = useCallback(
    async (
      targetDate,
      targetFilter,
      { showRefreshing = false, suppressError = false } = {},
    ) => {
      if (targetDate > getTodayDate()) {
        setDateError(FUTURE_DATE_ERROR)
        setListLoading(false)
        setListRefreshing(false)
        return false
      }

      const requestId = ++listRequestIdRef.current
      setDateError('')

      if (!suppressError) {
        setListError('')
      }

      if (showRefreshing) {
        setListRefreshing(true)
      } else {
        setListLoading(true)
      }

      try {
        const data = await getDailyCollectionList(targetDate, targetFilter)
        if (requestId !== listRequestIdRef.current) {
          return false
        }

        setCustomers(Array.isArray(data?.customers) ? data.customers : [])
        setRefreshWarning('')
        return true
      } catch (err) {
        if (requestId !== listRequestIdRef.current) {
          return false
        }

        if (!suppressError) {
          setListError(getCollectionErrorMessage(err))
        }
        return false
      } finally {
        if (requestId === listRequestIdRef.current) {
          setListLoading(false)
          setListRefreshing(false)
        }
      }
    },
    [],
  )

  const loadCustomerWorkspace = useCallback(
    async (customerId, targetDate) => {
      const requestId = ++workspaceRequestIdRef.current
      setWorkspaceLoading(true)
      setWorkspaceError('')

      try {
        const data = await getCustomerDailyCollection(customerId, targetDate)
        if (requestId !== workspaceRequestIdRef.current) {
          return
        }
        setCustomerData(data)
        setWorkspaceVersion((prev) => prev + 1)
      } catch (err) {
        if (requestId !== workspaceRequestIdRef.current) {
          return
        }
        setWorkspaceError(getCollectionErrorMessage(err))
      } finally {
        if (requestId === workspaceRequestIdRef.current) {
          setWorkspaceLoading(false)
        }
      }
    },
    [],
  )

  const refreshCustomerWorkspace = useCallback(
    async (customerId, targetDate) => {
      const requestId = ++workspaceRequestIdRef.current
      const data = await getCustomerDailyCollection(customerId, targetDate)
      if (requestId !== workspaceRequestIdRef.current) {
        return null
      }
      // Do not increment workspaceVersion so staged drafts are preserved
      setCustomerData(data)
      return data
    },
    [],
  )

  useEffect(() => {
    let active = true
    const requestId = ++listRequestIdRef.current
    const initialDate = getTodayDate()

    getDailyCollectionList(initialDate, 'ALL')
      .then((data) => {
        if (!active || requestId !== listRequestIdRef.current) return
        setCustomers(Array.isArray(data?.customers) ? data.customers : [])
        setListError('')
        setRefreshWarning('')
      })
      .catch((err) => {
        if (!active || requestId !== listRequestIdRef.current) return
        setListError(getCollectionErrorMessage(err))
      })
      .finally(() => {
        if (!active || requestId !== listRequestIdRef.current) return
        setListLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  const handleDateChange = (nextDate) => {
    setSuccessMessage('')
    setRefreshWarning('')

    const resolvedDate = nextDate || todayDate
    setCollectionDate(resolvedDate)

    if (resolvedDate > todayDate) {
      listRequestIdRef.current += 1
      setDateError(FUTURE_DATE_ERROR)
      setListLoading(false)
      setListRefreshing(false)
      return
    }

    loadCustomers(resolvedDate, statusFilter)
  }

  const handleStatusFilterChange = (nextFilter) => {
    setSuccessMessage('')
    setStatusFilter(nextFilter)
    if (!dateError && collectionDate <= todayDate) {
      loadCustomers(collectionDate, nextFilter)
    }
  }

  const handleSelectCustomer = (customer) => {
    if (dateError || collectionDate > todayDate) {
      setDateError(FUTURE_DATE_ERROR)
      return
    }

    setSuccessMessage('')
    setRefreshWarning('')
    setSelectedCustomer(customer)
    setCustomerData(null)
    loadCustomerWorkspace(customer.customer_id, collectionDate)
  }

  const handleBackToCustomers = () => {
    workspaceRequestIdRef.current += 1
    setSelectedCustomer(null)
    setCustomerData(null)
    setWorkspaceError('')
  }

  const handleCustomerLeaveCompleted = useCallback(async () => {
    return loadCustomers(collectionDate, statusFilter, {
      suppressError: true,
    })
  }, [collectionDate, statusFilter, loadCustomers])

  const handleSubmissionSuccess = async (response, customerName) => {
    workspaceRequestIdRef.current += 1
    setSelectedCustomer(null)
    setCustomerData(null)
    setWorkspaceError('')

    const txnCount = Number(response?.transaction_count || 0)
    const leaveCreated = Number(response?.leave_actions?.created_count || 0)
    const parts = []
    if (txnCount > 0) {
      parts.push(
        `${txnCount} payment${txnCount === 1 ? '' : 's'} (${formatINR(
          response?.total_payment_amount,
        )})`,
      )
    }
    if (leaveCreated > 0) {
      parts.push(`${leaveCreated} leave${leaveCreated === 1 ? '' : 's'}`)
    }

    setSuccessMessage(
      parts.length > 0
        ? `Recorded ${parts.join(' and ')} for ${customerName}.`
        : `Collection submitted for ${customerName}.`,
    )

    const refreshed = await loadCustomers(collectionDate, statusFilter, {
      suppressError: true,
    })

    if (!refreshed) {
      setRefreshWarning(
        'Collection was recorded successfully, but the customer list could not be refreshed. Please refresh.',
      )
    }
  }

  return (
    <AppLayout>
      <div className="space-y-5">
      {/* Page Header */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="inline-flex items-center gap-1.5 text-slate-400 transition hover:text-white"
            >
              <ArrowLeft size={14} />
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
            <span className="text-emerald-400">Daily Collection</span>
          </div>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Daily Collection
          </h1>

          <p className="mt-1 text-sm text-slate-400">
            Record daily customer payments and account-wise leaves.
          </p>
        </div>
      </div>

      {/* Notifications */}
      {successMessage && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={18} className="shrink-0 text-emerald-400" />
            <span>{successMessage}</span>
          </div>

          <button
            type="button"
            onClick={() => setSuccessMessage('')}
            className="rounded-lg p-1 text-emerald-300/80 hover:bg-emerald-500/20 hover:text-white"
            aria-label="Dismiss notification"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {refreshWarning && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-sm text-amber-200">
          <div className="flex items-center gap-2">
            <AlertTriangle size={18} className="shrink-0 text-amber-400" />
            <span>{refreshWarning}</span>
          </div>

          <button
            type="button"
            onClick={() =>
              loadCustomers(collectionDate, statusFilter, {
                showRefreshing: true,
              })
            }
            className="self-end sm:self-center rounded-lg border border-amber-500/40 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/20"
          >
            Refresh list
          </button>
        </div>
      )}

      {/* Main Content */}
      {selectedCustomer ? (
        <DailyCustomerWorkspace
          key={`${selectedCustomer.customer_id}:${workspaceVersion}:${statusFilter}`}
          selectedCustomerSummary={selectedCustomer}
          customerData={customerData}
          collectionDate={collectionDate}
          todayDate={todayDate}
          statusFilter={statusFilter}
          loading={workspaceLoading}
          error={workspaceError}
          onRetryLoad={() =>
            loadCustomerWorkspace(selectedCustomer.customer_id, collectionDate)
          }
          onRefreshCustomerData={() =>
            refreshCustomerWorkspace(
              selectedCustomer.customer_id,
              collectionDate,
            )
          }
          onCustomerLeaveCompleted={handleCustomerLeaveCompleted}
          onBackToCustomers={handleBackToCustomers}
          onSubmissionSuccess={handleSubmissionSuccess}
        />
      ) : (
        <DailyCustomerList
          collectionDate={collectionDate}
          todayDate={todayDate}
          dateError={dateError}
          onDateChange={handleDateChange}
          statusFilter={statusFilter}
          onStatusFilterChange={handleStatusFilterChange}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          customers={customers}
          loading={listLoading}
          refreshing={listRefreshing}
          error={listError}
          onRefresh={() =>
            loadCustomers(collectionDate, statusFilter, {
              showRefreshing: true,
            })
          }
          onSelectCustomer={handleSelectCustomer}
        />
      )}
      </div>
    </AppLayout>
  )
}
