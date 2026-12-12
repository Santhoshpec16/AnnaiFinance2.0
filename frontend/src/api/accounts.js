import api from './axios'

// Fetch all accounts
export const getAccounts = async () => {
  const response = await api.get('/accounts')
  return response.data
}

// Fetch complete account details, including LoanCycles
export const getAccountById = async (accountId) => {
  const response = await api.get(`/accounts/${accountId}`)
  return response.data
}

// Alias for clarity when fetching the complete details response
export const getAccountDetails = getAccountById

// Fetch accounts belonging to a customer
export const getCustomerAccounts = async (customerId) => {
  const response = await api.get(
    `/accounts/customer/${customerId}`
  )
  return response.data
}

// Create account with its mandatory initial LoanCycle
export const createAccount = async (accountData) => {
  const response = await api.post('/accounts', accountData)
  return response.data
}

// Update account notes
export const updateAccount = async (accountId, accountData) => {
  const response = await api.patch(
    `/accounts/${accountId}`,
    accountData
  )
  return response.data
}

// Verify account closure eligibility
export const verifyAccountClosure = async (accountId) => {
  const response = await api.get(
    `/accounts/${accountId}/closure-verification`
  )
  return response.data
}

// Completely close or renew an account
export const closeOrRenewAccount = async (
  accountId,
  closureData
) => {
  const response = await api.post(
    `/accounts/${accountId}/closure`,
    closureData
  )
  return response.data
}