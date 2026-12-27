import api from './axios'

// Fetch customer summaries for Daily Collection on a given date and status filter
export const getDailyCollectionList = async (
  collectionDate,
  statusFilter = 'ALL',
) => {
  const response = await api.get('/collections/daily', {
    params: {
      collection_date: collectionDate,
      status_filter: statusFilter,
    },
  })
  return response.data
}

// Fetch all eligible active accounts for one customer on a given date
export const getCustomerDailyCollection = async (
  customerId,
  collectionDate,
) => {
  const response = await api.get(
    `/collections/daily/customers/${customerId}`,
    {
      params: {
        collection_date: collectionDate,
      },
    },
  )
  return response.data
}

// Submit payments and/or leave actions atomically for a single customer
export const submitCustomerCollection = async (submissionData) => {
  const response = await api.post(
    '/collections/customer-submission',
    submissionData,
  )
  return response.data
}

// Mark all eligible unmarked accounts of a customer as LEAVE for a given date
export const markCustomerLeave = async (leaveData) => {
  const response = await api.post('/collections/leave/customer', leaveData)
  return response.data
}

// Atomically collect standard daily amounts for all eligible accounts of a customer
export const completeCustomerCollection = async (customerId, payload) => {
  const response = await api.post(
    `/collections/customers/${customerId}/complete-collection`,
    payload,
  )
  return response.data
}

const buildHistoryParams = (params = {}) => {
  const query = {}

  if (params.from_date) {
    query.from_date = params.from_date
  }
  if (params.to_date) {
    query.to_date = params.to_date
  }
  if (params.payment_method === 'CASH' || params.payment_method === 'UPI') {
    query.payment_method = params.payment_method
  }
  if (params.limit !== undefined && params.limit !== null) {
    query.limit = params.limit
  }
  if (params.offset !== undefined && params.offset !== null) {
    query.offset = params.offset
  }

  return query
}

// Fetch paginated collection history across all accounts for a customer
export const getCustomerCollectionHistory = async (customerId, params = {}) => {
  const response = await api.get(
    `/collections/customers/${customerId}/history`,
    {
      params: buildHistoryParams(params),
    },
  )
  return response.data
}

// Fetch paginated collection history for a single account
export const getAccountCollectionHistory = async (accountId, params = {}) => {
  const response = await api.get(
    `/collections/accounts/${accountId}/history`,
    {
      params: buildHistoryParams(params),
    },
  )
  return response.data
}

// Correct an existing effective payment (Payment -> Payment)
export const correctCollectionTransaction = async (
  transactionId,
  correctionData,
) => {
  const response = await api.post(
    `/collections/transactions/${transactionId}/correction`,
    correctionData,
  )
  return response.data
}

// Convert an existing effective payment into Leave (Payment -> Leave)
export const convertPaymentToLeave = async (transactionId, conversionData) => {
  const response = await api.post(
    `/collections/transactions/${transactionId}/convert-to-leave`,
    conversionData,
  )
  return response.data
}
