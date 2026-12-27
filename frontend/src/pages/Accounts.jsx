import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowDownUp,
  Building2,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  IndianRupee,
  Eye,
  FileText,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  UserRound,
  X,
} from 'lucide-react'

import { getCustomers } from '../api/customers'
import { getAccounts, getAccountDetails } from '../api/accounts'
import AppLayout from '../components/layout/AppLayout'
import AccountCreateModal from '../components/accounts/AccountCreateModal'
import AccountDetailsModal from '../components/accounts/AccountDetailsModal'
import { StatusBadge } from '../components/accounts/Modal'
import {
  formatDate,
  formatReferenceNumber,
  getErrorMessage,
  normalizeListResponse,
} from '../utils/accounts'

const ACCOUNT_STATUS_FILTERS = ['ALL', 'ACTIVE', 'CLOSED']

const getCustomerName = (customer) =>
  customer?.full_name || 'Unknown customer'

const getCustomerMobile = (customer) =>
  customer?.mobile_number || '—'

const getAccountName = (account, customer) =>
  `${getCustomerName(customer)} #${account.account_number}`

const fetchDirectoryData = async () => {
  const [accountResponse, customerResponse] = await Promise.all([
    getAccounts(),
    getCustomers(),
  ])

  return {
    accountData: normalizeListResponse(accountResponse, ['accounts']),
    customerData: normalizeListResponse(customerResponse, ['customers']),
  }
}

function SummaryCard({ title, value, description, icon: Icon }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-slate-400">{title}</p>
          <h3 className="mt-3 text-3xl font-semibold text-white">{value}</h3>
          <p className="mt-2 text-xs text-slate-500">{description}</p>
        </div>

        <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-3">
          <Icon size={21} className="text-emerald-400" />
        </div>
      </div>
    </div>
  )
}

export default function Accounts() {
  const [accounts, setAccounts] = useState([])
  const [customers, setCustomers] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [pageError, setPageError] = useState('')
  const [refreshWarning, setRefreshWarning] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  const [search, setSearch] = useState('')
  const [customerFilter, setCustomerFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [selectedAccount, setSelectedAccount] = useState(null)

  const loadData = useCallback(
    async ({ showRefreshing = false, suppressPageError = false } = {}) => {
      setPageError('')
      if (showRefreshing) {
        setRefreshing(true)
      }

      try {
        const { accountData, customerData } = await fetchDirectoryData()

        setAccounts(accountData)
        setCustomers(customerData)
        setRefreshWarning('')
        setSelectedAccount((previous) =>
          previous
            ? accountData.find((item) => item.id === previous.id) || previous
            : null,
        )
        return true
      } catch (error) {
        if (!suppressPageError) {
          setPageError(getErrorMessage(error))
        }
        return false
      } finally {
        if (showRefreshing) {
          setRefreshing(false)
        }
      }
    },
    [],
  )

  useEffect(() => {
    let active = true

    fetchDirectoryData()
      .then(({ accountData, customerData }) => {
        if (!active) return

        setAccounts(accountData)
        setCustomers(customerData)
      })
      .catch((error) => {
        if (active) {
          setPageError(getErrorMessage(error))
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
  }, [])

  const customerMap = useMemo(
    () =>
      new Map(
        customers.map((customer) => [String(customer.id), customer]),
      ),
    [customers],
  )

  const filteredAccounts = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase()

    return accounts.filter((account) => {
      const customer = customerMap.get(String(account.customer_id))

      const matchesCustomer =
        customerFilter === 'ALL' ||
        String(account.customer_id) === customerFilter

      const matchesStatus =
        statusFilter === 'ALL' ||
        String(account.status || '').toUpperCase() === statusFilter

      const searchableValues = [
        account.account_number,
        `#${account.account_number}`,
        account.id,
        account.status,
        customer?.full_name,
        customer?.mobile_number,
        customer?.area,
      ]

      const matchesSearch =
        !normalizedSearch ||
        searchableValues.some((value) =>
          String(value || '').toLowerCase().includes(normalizedSearch),
        )

      return matchesCustomer && matchesStatus && matchesSearch
    })
  }, [accounts, customerMap, customerFilter, statusFilter, search])

  const activeAccountsCount = useMemo(
    () => accounts.filter((account) => account.status === 'ACTIVE').length,
    [accounts],
  )

  const closedAccountsCount = useMemo(
    () => accounts.filter((account) => account.status === 'CLOSED').length,
    [accounts],
  )

  const customersWithAccounts = useMemo(
    () =>
      new Set(accounts.map((account) => String(account.customer_id))).size,
    [accounts],
  )

  const accountsCreatedThisMonth = useMemo(() => {
    const now = new Date()

    return accounts.filter((account) => {
      if (!account.created_at) return false

      const createdDate = new Date(account.created_at)

      return (
        !Number.isNaN(createdDate.getTime()) &&
        createdDate.getMonth() === now.getMonth() &&
        createdDate.getFullYear() === now.getFullYear()
      )
    }).length
  }, [accounts])

  const handleAccountCreated = async (createdAccount) => {
    setSuccessMessage('')
    setRefreshWarning('')

    const [refreshed, detailsResult] = await Promise.all([
      loadData({ suppressPageError: true }),
      createdAccount?.id
        ? getAccountDetails(createdAccount.id).catch(() => null)
        : Promise.resolve(null),
    ])

    const initialCycle = detailsResult?.current_loan_cycle || null
    const formattedRef = formatReferenceNumber(
      initialCycle?.reference_year,
      initialCycle?.reference_number,
    )
    const refNotice =
      formattedRef !== '—'
        ? ` Reference No: ${formattedRef}.`
        : ' Open Account Details to view the generated Reference Number.'

    if (!refreshed) {
      setRefreshWarning(
        `Account was created successfully.${refNotice} The account directory could not be refreshed. Please refresh the directory.`,
      )
      return
    }

    setSuccessMessage(
      `Account and first loan created successfully.${refNotice}`,
    )
  }

  const handleAccountUpdated = async (options) => loadData(options)

  const selectedCustomer = selectedAccount
    ? customerMap.get(String(selectedAccount.customer_id))
    : null

  const hasActiveFilters =
    search.trim() !== '' || customerFilter !== 'ALL' || statusFilter !== 'ALL'

  return (
    <AppLayout>
      <div className="space-y-6">
      {/* Page heading */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Building2 size={15} />
            <span>Management</span>
            <span>/</span>
            <span className="text-emerald-400">Accounts</span>
          </div>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Account Management
          </h1>

          <p className="mt-2 text-sm text-slate-400">
            Manage customer accounts and loans.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setSuccessMessage('')
            setShowCreateModal(true)
          }}
          className="flex items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
        >
          <Plus size={18} />
          Create account
        </button>
      </div>

      {/* Notifications */}
      {pageError && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/20 bg-rose-500/10 p-4">
          <div className="flex items-center gap-2 text-sm text-rose-300">
            <AlertCircle size={18} className="shrink-0" />
            <span>{pageError}</span>
          </div>

          <button
            type="button"
            onClick={() => {
              setLoading(true)
              loadData().finally(() => setLoading(false))
            }}
            className="flex shrink-0 items-center gap-1.5 text-xs font-semibold text-rose-300 hover:text-white"
          >
            <RefreshCw size={14} />
            Retry
          </button>
        </div>
      )}

      {refreshWarning && (
        <div className="flex flex-col justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-2 text-sm text-amber-200">
            <AlertTriangle size={18} className="shrink-0 text-amber-400" />
            <span>{refreshWarning}</span>
          </div>

          <div className="flex shrink-0 items-center gap-3 self-end sm:self-center">
            <button
              type="button"
              onClick={() => loadData({ showRefreshing: true })}
              disabled={refreshing}
              className="flex items-center gap-1.5 rounded-lg border border-amber-500/40 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50"
            >
              <RefreshCw
                size={13}
                className={refreshing ? 'animate-spin' : ''}
              />
              Refresh directory
            </button>

            <button
              type="button"
              onClick={() => setRefreshWarning('')}
              aria-label="Dismiss warning"
              className="text-amber-300 hover:text-white"
            >
              <X size={17} />
            </button>
          </div>
        </div>
      )}

      {successMessage && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-4 text-sm text-emerald-400">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={18} className="shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button
            type="button"
            onClick={() => setSuccessMessage('')}
            aria-label="Dismiss notification"
          >
            <X size={17} />
          </button>
        </div>
      )}

      {/* Summary cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <SummaryCard
          title="Total accounts"
          value={loading ? '—' : accounts.length}
          description={
            loading
              ? 'All registered accounts'
              : `${activeAccountsCount} active · ${closedAccountsCount} closed`
          }
          icon={Building2}
        />

        <SummaryCard
          title="Customers with accounts"
          value={loading ? '—' : customersWithAccounts}
          description="Unique customers"
          icon={UserRound}
        />

        <SummaryCard
          title="Created this month"
          value={loading ? '—' : accountsCreatedThisMonth}
          description="New accounts this month"
          icon={CalendarDays}
        />
      </div>

      {/* Directory */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
        <div className="flex flex-col gap-4 border-b border-slate-800 p-5">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Account directory
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Browse, filter, and manage all customer accounts.
            </p>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap lg:flex-nowrap lg:items-center">
            <div className="relative min-w-0 flex-1 sm:min-w-[220px]">
              <Search
                size={17}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />

              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search account, name, mobile..."
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-emerald-500"
              />
            </div>

            <div className="relative min-w-0 sm:w-48 lg:shrink-0">
              <ArrowDownUp
                size={15}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />

              <select
                value={customerFilter}
                onChange={(event) => setCustomerFilter(event.target.value)}
                className="w-full appearance-none rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-9 pr-9 text-sm text-slate-300 outline-none transition focus:border-emerald-500"
              >
                <option value="ALL">All customers</option>

                {customers.map((customer) => (
                  <option key={customer.id} value={String(customer.id)}>
                    {customer.full_name}
                  </option>
                ))}
              </select>

              <ChevronDown
                size={15}
                className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
            </div>

            <div className="relative min-w-0 sm:w-36">
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                aria-label="Filter by account status"
                className="w-full appearance-none rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 pr-9 text-sm text-slate-300 outline-none transition focus:border-emerald-500"
              >
                {ACCOUNT_STATUS_FILTERS.map((status) => (
                  <option key={status} value={status}>
                    {status === 'ALL' ? 'All statuses' : status}
                  </option>
                ))}
              </select>

              <ChevronDown
                size={15}
                className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
            </div>

            <button
              type="button"
              onClick={() => loadData({ showRefreshing: true })}
              disabled={loading || refreshing}
              title="Refresh accounts"
              className="flex items-center justify-center gap-2 rounded-xl border border-slate-700 px-3.5 py-2.5 text-sm text-slate-300 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw
                size={16}
                className={loading || refreshing ? 'animate-spin' : ''}
              />
              <span className="sm:hidden">Refresh</span>
            </button>
          </div>
        </div>

        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3">
          <p className="text-xs text-slate-500">
            Showing{' '}
            <span className="font-semibold text-slate-300">
              {filteredAccounts.length}
            </span>{' '}
            of {accounts.length} accounts
          </p>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={() => {
                setSearch('')
                setCustomerFilter('ALL')
                setStatusFilter('ALL')
              }}
              className="text-xs font-medium text-slate-400 transition hover:text-emerald-400"
            >
              Clear filters
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[840px] text-left">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/50">
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Account
                </th>
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Customer
                </th>
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Mobile
                </th>
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Area
                </th>
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Status
                </th>
                <th className="px-5 py-4 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Created
                </th>
                <th className="px-5 py-4 text-right text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Action
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-5 py-16 text-center">
                    <div className="flex flex-col items-center gap-3 text-slate-500">
                      <LoaderCircle
                        size={25}
                        className="animate-spin text-emerald-400"
                      />
                      <span className="text-sm">Loading accounts...</span>
                    </div>
                  </td>
                </tr>
              ) : filteredAccounts.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-16 text-center">
                    <div className="flex flex-col items-center">
                      <div className="rounded-2xl bg-slate-800 p-4">
                        <FileText size={25} className="text-slate-500" />
                      </div>

                      <p className="mt-4 font-medium text-slate-300">
                        No accounts found
                      </p>

                      <p className="mt-1 text-sm text-slate-500">
                        {accounts.length === 0
                          ? 'Create an account to get started.'
                          : 'Try changing your search or filters.'}
                      </p>

                      {accounts.length === 0 && (
                        <button
                          type="button"
                          onClick={() => setShowCreateModal(true)}
                          className="mt-4 flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
                        >
                          <Plus size={16} />
                          Create account
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                filteredAccounts.map((account) => {
                  const customer = customerMap.get(String(account.customer_id))
                  const isClosed = account.status === 'CLOSED'

                  return (
                    <tr
                      key={account.id}
                      className="transition hover:bg-slate-800/40"
                    >
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-3">
                          <div
                            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${
                              isClosed
                                ? 'border-slate-700 bg-slate-800/80'
                                : 'border-emerald-500/20 bg-emerald-500/10'
                            }`}
                          >
                            <IndianRupee
                              size={19}
                              className={
                                isClosed ? 'text-slate-400' : 'text-emerald-400'
                              }
                            />
                          </div>

                          <div>
                            <p className="font-semibold text-white">
                              {getAccountName(account, customer)}
                            </p>
                            <p className="mt-0.5 text-xs text-slate-500">
                              Account #{account.account_number}
                            </p>
                          </div>
                        </div>
                      </td>

                      <td className="px-5 py-4">
                        <p className="text-sm font-medium text-slate-200">
                          {customer?.full_name || 'Unknown customer'}
                        </p>
                        {customer?.status && customer.status !== 'ACTIVE' && (
                          <p className="mt-0.5 text-[11px] text-amber-400">
                            Customer {customer.status}
                          </p>
                        )}
                      </td>

                      <td className="px-5 py-4 text-sm text-slate-400">
                        {getCustomerMobile(customer)}
                      </td>

                      <td className="px-5 py-4 text-sm text-slate-400">
                        {customer?.area || '—'}
                      </td>

                      <td className="px-5 py-4">
                        <StatusBadge status={account.status || 'ACTIVE'} />
                      </td>

                      <td className="px-5 py-4 text-sm text-slate-400">
                        {formatDate(account.created_at)}
                      </td>

                      <td className="px-5 py-4 text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedAccount(account)}
                          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-emerald-500/40 hover:bg-emerald-500/10 hover:text-emerald-400"
                        >
                          <Eye size={14} />
                          View
                        </button>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modals */}
      {showCreateModal && (
        <AccountCreateModal
          customers={customers}
          onClose={() => setShowCreateModal(false)}
          onCreated={handleAccountCreated}
        />
      )}

      {selectedAccount && (
        <AccountDetailsModal
          key={selectedAccount.id}
          account={selectedAccount}
          customer={selectedCustomer}
          onClose={() => setSelectedAccount(null)}
          onUpdated={handleAccountUpdated}
        />
      )}
      </div>
    </AppLayout>
  )
}
