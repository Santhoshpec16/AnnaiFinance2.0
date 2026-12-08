import api from './axios'

// Fetch all customers
export const getCustomers = async () => {
  const response = await api.get('/customers')
  return response.data
}

// Fetch a customer by ID
export const getCustomerById = async (customerId) => {
  const response = await api.get(`/customers/${customerId}`)
  return response.data
}

// Register a new customer
export const createCustomer = async (customerData) => {
  const response = await api.post('/customers', customerData)
  return response.data
}

// Update customer information
export const updateCustomer = async (customerId, customerData) => {
  const response = await api.patch(
    `/customers/${customerId}`,
    customerData
  )

  return response.data
}

// Activate, deactivate or block a customer
export const updateCustomerStatus = async (customerId, status) => {
  const response = await api.patch(
    `/customers/${customerId}/status`,
    { status }
  )

  return response.data
}