import api from './axios'

// Fetch all registered owners
export const getOwners = async () => {
  const response = await api.get('/owners')
  return response.data
}

// Create an additional owner
export const createOwner = async (ownerData) => {
  const response = await api.post('/owners', ownerData)
  return response.data
}

// Activate or deactivate an owner
export const updateOwnerStatus = async (ownerId, isActive) => {
  const response = await api.patch(
    `/owners/${ownerId}/status`,
    { is_active: isActive }
  )

  return response.data
}