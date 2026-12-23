import { useMemo, useState } from 'react'
import {
  AlertCircle,
  Check,
  CreditCard,
  Phone,
  RefreshCw,
  Search,
  User,
  Users,
  X,
} from 'lucide-react'

import { formatAccountName } from '../../utils/collections'
import {
  ALL_ACCOUNTS_SCOPE,
  filterAndSortCustomers,
} from '../../utils/collectionHistory'

export default function HistoryCustomerSelector({
  customers,
  customersLoading,
  customersError,
  onRetryCustomers,
  searchQuery,
  onSearchChange,
  selectedCustomerId,
  selectedCustomer,
  onSelectCustomer,
  onClearCustomer,
  accounts,
  accountsLoading,
  accountsError,
  onRetryAccounts,
  selectedAccountId,
  onSelectAccount,
  urlCustomerError,
  urlAccountError,
}) {
  const [pickerOpen, setPickerOpen] = useState(false)

  const filteredCustomers = useMemo(
    () => filterAndSortCustomers(customers, searchQuery),
    [customers, searchQuery]
  )

  const showCustomerPicker = !selectedCustomer || pickerOpen

  function handleCustomerPick(customer) {
    setPickerOpen(false)
    onSelectCustomer(customer.id)
  }

  function handleOpenPicker() {
    setPickerOpen(true)
  }

  function handleClear() {
    setPickerOpen(false)
    onClearCustomer()
  }

  return (
    <div className="space-y-4">
      {(urlCustomerError || urlAccountError) && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0 text-amber-400" />
          <div className="space-y-1">
            {urlCustomerError && <p>{urlCustomerError}</p>}
            {urlAccountError && <p>{urlAccountError}</p>}
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Customer Selector Panel */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
                <User size={16} />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-white">Customer</h2>
                <p className="text-xs text-slate-400">
                  Search and select a customer to inspect history
                </p>
              </div>
            </div>

            {selectedCustomer && !showCustomerPicker && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleOpenPicker}
                  className="rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
                >
                  Change
                </button>
                <button
                  type="button"
                  onClick={handleClear}
                  className="rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 text-xs font-medium text-slate-400 transition hover:border-slate-700 hover:text-white"
                >
                  Clear
                </button>
              </div>
            )}

            {selectedCustomer && showCustomerPicker && (
              <button
                type="button"
                onClick={() => setPickerOpen(false)}
                className="rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:text-white"
              >
                Done
              </button>
            )}
          </div>

          {selectedCustomer && !showCustomerPicker && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-white">
                    {selectedCustomer.full_name}
                  </p>
                  <p className="mt-0.5 inline-flex items-center gap-1.5 text-xs text-slate-300">
                    <Phone size={12} className="text-emerald-400" />
                    {selectedCustomer.mobile_number || 'No mobile number'}
                  </p>
                </div>
                {selectedCustomer.status && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      selectedCustomer.status === 'ACTIVE'
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {selectedCustomer.status}
                  </span>
                )}
              </div>
            </div>
          )}

          {showCustomerPicker && (
            <div className="space-y-3">
              {customersLoading ? (
                <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-5 text-sm text-slate-400">
                  <RefreshCw size={16} className="animate-spin text-emerald-400" />
                  <span>Loading customers...</span>
                </div>
              ) : customersError ? (
                <div className="flex flex-col gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-start gap-2">
                    <AlertCircle size={16} className="mt-0.5 shrink-0 text-rose-400" />
                    <span>{customersError}</span>
                  </div>
                  <button
                    type="button"
                    onClick={onRetryCustomers}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-rose-400/30 bg-rose-500/20 px-3 py-1.5 text-xs font-medium text-rose-100 transition hover:bg-rose-500/30"
                  >
                    <RefreshCw size={13} />
                    Retry
                  </button>
                </div>
              ) : customers.length === 0 ? (
                <div className="flex flex-col items-center justify-center rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-6 text-center">
                  <Users size={22} className="mb-2 text-slate-500" />
                  <p className="text-sm font-medium text-slate-300">
                    No customers available
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Create a customer first to inspect collection history.
                  </p>
                </div>
              ) : (
                <>
                  <div className="relative">
                    <Search
                      size={16}
                      className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-slate-500"
                    />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(event) => onSearchChange(event.target.value)}
                      placeholder="Search customer by name or mobile..."
                      aria-label="Search customer by name or mobile"
                      className="w-full rounded-xl border border-slate-700 bg-slate-950/70 py-2.5 pr-9 pl-9 text-sm text-white placeholder-slate-500 transition outline-none focus:border-emerald-500"
                    />
                    {searchQuery && (
                      <button
                        type="button"
                        onClick={() => onSearchChange('')}
                        aria-label="Clear customer search"
                        className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded p-1 text-slate-400 transition hover:text-white"
                      >
                        <X size={14} />
                      </button>
                    )}
                  </div>

                  {filteredCustomers.length === 0 ? (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-5 text-center text-sm text-slate-400">
                      No customers match &ldquo;{searchQuery}&rdquo;.
                    </div>
                  ) : (
                    <ul
                      role="listbox"
                      aria-label="Customers"
                      className="max-h-60 divide-y divide-slate-800/80 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/60"
                    >
                      {filteredCustomers.map((customer) => {
                        const isSelected =
                          String(customer.id) === String(selectedCustomerId)
                        return (
                          <li key={customer.id}>
                            <button
                              type="button"
                              onClick={() => handleCustomerPick(customer)}
                              className={`flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition ${
                                isSelected
                                  ? 'bg-emerald-500/15 text-white'
                                  : 'text-slate-200 hover:bg-slate-800/70'
                              }`}
                            >
                              <div className="min-w-0">
                                <p className="truncate text-sm font-medium">
                                  {customer.full_name}
                                </p>
                                <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
                                  <Phone size={11} />
                                  <span>
                                    {customer.mobile_number || 'No mobile number'}
                                  </span>
                                </p>
                              </div>
                              <div className="flex shrink-0 items-center gap-2">
                                {customer.status && (
                                  <span
                                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                      customer.status === 'ACTIVE'
                                        ? 'bg-emerald-500/15 text-emerald-300'
                                        : 'bg-slate-800 text-slate-400'
                                    }`}
                                  >
                                    {customer.status}
                                  </span>
                                )}
                                {isSelected && (
                                  <Check size={15} className="text-emerald-400" />
                                )}
                              </div>
                            </button>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </>
              )}
            </div>
          )}
        </section>

        {/* Account Scope Selector Panel */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:p-5">
          <div className="mb-3 flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
              <CreditCard size={16} />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">Account Scope</h2>
              <p className="text-xs text-slate-400">
                View all accounts together or focus on a single account
              </p>
            </div>
          </div>

          {!selectedCustomerId ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 px-4 py-6 text-center text-sm text-slate-400">
              Select a customer first to choose All Accounts or an individual
              account.
            </div>
          ) : accountsLoading ? (
            <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-5 text-sm text-slate-400">
              <RefreshCw size={16} className="animate-spin text-emerald-400" />
              <span>Loading customer accounts...</span>
            </div>
          ) : accountsError ? (
            <div className="flex flex-col gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-2">
                <AlertCircle size={16} className="mt-0.5 shrink-0 text-rose-400" />
                <span>{accountsError}</span>
              </div>
              <button
                type="button"
                onClick={onRetryAccounts}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-rose-400/30 bg-rose-500/20 px-3 py-1.5 text-xs font-medium text-rose-100 transition hover:bg-rose-500/30"
              >
                <RefreshCw size={13} />
                Retry
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <div>
                <label
                  htmlFor="history-account-scope"
                  className="mb-1.5 block text-xs font-medium text-slate-400"
                >
                  Selected Scope
                </label>
                <select
                  id="history-account-scope"
                  value={selectedAccountId}
                  onChange={(event) => onSelectAccount(event.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white transition outline-none focus:border-emerald-500"
                >
                  <option value={ALL_ACCOUNTS_SCOPE}>
                    All Accounts ({accounts.length})
                  </option>
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {formatAccountName(
                        selectedCustomer?.full_name,
                        account.account_number
                      )}{' '}
                      ({account.status})
                    </option>
                  ))}
                </select>
              </div>

              {accounts.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-3 text-xs text-slate-400">
                  No accounts available for this customer.
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectAccount(ALL_ACCOUNTS_SCOPE)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                      selectedAccountId === ALL_ACCOUNTS_SCOPE
                        ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300'
                        : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white'
                    }`}
                  >
                    All Accounts
                  </button>
                  {accounts.map((account) => {
                    const isSelected =
                      String(selectedAccountId) === String(account.id)
                    return (
                      <button
                        key={account.id}
                        type="button"
                        onClick={() => onSelectAccount(account.id)}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                          isSelected
                            ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300'
                            : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white'
                        }`}
                      >
                        <span>
                          {formatAccountName(
                            selectedCustomer?.full_name,
                            account.account_number
                          )}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            account.status === 'ACTIVE'
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-slate-800 text-slate-400'
                          }`}
                        >
                          {account.status}
                        </span>
                      </button>
                    )
                  })}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
