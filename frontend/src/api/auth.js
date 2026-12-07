import api from './axios'

// Initial owner registration
export const setupOwner = async (ownerData) => {
  const response = await api.post('/auth/setup', ownerData)
  return response.data
}

// Owner login
export const loginOwner = async (credentials) => {
  const response = await api.post('/auth/login', credentials)
  return response.data
}

// Get currently authenticated owner
export const getCurrentOwner = async () => {
  const response = await api.get('/auth/me')
  return response.data
}