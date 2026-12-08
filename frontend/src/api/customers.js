import api from './axios'

export const getCustomers = async () => {
  const response = await api.get('/customers')
  return response.data
}

export const getCustomerById = async (customerId) => {
  const response = await api.get(`/customers/${customerId}`)
  return response.data
}

export const createCustomer = async (customerData) => {
  const response = await api.post('/customers', customerData)
  return response.data
}

export const updateCustomer = async (customerId, customerData) => {
  const response = await api.patch(
    `/customers/${customerId}`,
    customerData
  )
  return response.data
}

export const updateCustomerStatus = async (customerId, status) => {
  const response = await api.patch(
    `/customers/${customerId}/status`,
    { status }
  )
  return response.data
}
