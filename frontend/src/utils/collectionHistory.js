export const ALL_ACCOUNTS_SCOPE = 'ALL'
export const ALL_PAYMENT_METHODS = 'ALL'

export const DEFAULT_HISTORY_FILTERS = Object.freeze({
  customerId: '',
  accountId: ALL_ACCOUNTS_SCOPE,
  from_date: '',
  to_date: '',
  payment_method: ALL_PAYMENT_METHODS,
  offset: 0,
  limit: 25,
})

/**
 * Create a fresh filter state object with default Phase 2 values.
 */
export function createDefaultHistoryFilters(overrides = {}) {
  return {
    ...DEFAULT_HISTORY_FILTERS,
    ...overrides,
  }
}

/**
 * Normalize array or wrapped list responses from customer/account endpoints.
 */
export function normalizeList(response, keys = []) {
  if (Array.isArray(response)) {
    return response
  }

  for (const key of keys) {
    if (Array.isArray(response?.[key])) {
      return response[key]
    }
  }

  return []
}

/**
 * Filter customers by name or mobile number and sort alphabetically by full_name.
 */
export function filterAndSortCustomers(customers, searchQuery = '') {
  const list = Array.isArray(customers) ? [...customers] : []
  const normalizedQuery = String(searchQuery || '').trim().toLowerCase()

  const filtered = normalizedQuery
    ? list.filter((customer) => {
        const name = String(customer?.full_name || '').toLowerCase()
        const mobile = String(customer?.mobile_number || '').toLowerCase()
        return (
          name.includes(normalizedQuery) || mobile.includes(normalizedQuery)
        )
      })
    : list

  filtered.sort((a, b) =>
    String(a?.full_name || '').localeCompare(String(b?.full_name || ''), undefined, {
      sensitivity: 'base',
    })
  )

  return filtered
}

/**
 * Validate a requested URL accountId against a customer's loaded accounts.
 * Falls back safely to ALL_ACCOUNTS_SCOPE when invalid or mismatched.
 */
export function resolveAccountScopeFromUrl(requestedAccountId, customerAccounts) {
  const normalizedAccountId = String(requestedAccountId || '').trim()

  if (
    !normalizedAccountId ||
    normalizedAccountId.toUpperCase() === ALL_ACCOUNTS_SCOPE
  ) {
    return {
      accountId: ALL_ACCOUNTS_SCOPE,
      invalidUrlAccountError: '',
    }
  }

  const accounts = Array.isArray(customerAccounts) ? customerAccounts : []
  const matched = accounts.find(
    (account) => String(account?.id || '') === normalizedAccountId
  )

  if (!matched) {
    return {
      accountId: ALL_ACCOUNTS_SCOPE,
      invalidUrlAccountError:
        'The account specified in the URL was not found or does not belong to the selected customer. Showing All Accounts instead.',
    }
  }

  return {
    accountId: String(matched.id),
    invalidUrlAccountError: '',
  }
}

/**
 * Determine which backend history endpoint target corresponds to the filter state.
 * Returns null if no customer is selected so no history request is issued.
 */
export function getHistoryQueryTarget(filters) {
  const customerId = String(filters?.customerId || '').trim()
  if (!customerId) {
    return null
  }

  const accountId = String(filters?.accountId || ALL_ACCOUNTS_SCOPE).trim()
  if (!accountId || accountId === ALL_ACCOUNTS_SCOPE) {
    return {
      mode: 'CUSTOMER',
      customerId,
    }
  }

  return {
    mode: 'ACCOUNT',
    accountId,
  }
}

/**
 * Return updated filters when switching customers (resets account scope and offset).
 */
export function applyCustomerChange(filters, nextCustomerId) {
  const normalizedCustomerId = String(nextCustomerId || '').trim()
  return {
    ...createDefaultHistoryFilters(),
    ...filters,
    customerId: normalizedCustomerId,
    accountId: ALL_ACCOUNTS_SCOPE,
    offset: 0,
  }
}

/**
 * Return updated filters when switching account scope (resets offset).
 */
export function applyAccountChange(filters, nextAccountId) {
  const normalizedAccountId = String(nextAccountId || '').trim()
  return {
    ...createDefaultHistoryFilters(),
    ...filters,
    accountId: normalizedAccountId || ALL_ACCOUNTS_SCOPE,
    offset: 0,
  }
}

/**
 * Build URL search parameter entries for Collection History.
 */
export function buildHistorySearchParams(filters) {
  const params = {}
  const customerId = String(filters?.customerId || '').trim()
  const accountId = String(filters?.accountId || ALL_ACCOUNTS_SCOPE).trim()

  if (customerId) {
    params.customerId = customerId
    if (accountId && accountId !== ALL_ACCOUNTS_SCOPE) {
      params.accountId = accountId
    }
  }

  return params
}
