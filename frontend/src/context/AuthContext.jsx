import { createContext, useContext, useEffect, useState } from 'react'
import {
  loginOwner,
  getCurrentOwner,
  setupOwner,
} from '../api/auth'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [owner, setOwner] = useState(null)
  const [loading, setLoading] = useState(true)

  // Restore an existing session when the application loads
  useEffect(() => {
    const restoreSession = async () => {
      const token = sessionStorage.getItem('access_token')

      if (!token) {
        setLoading(false)
        return
      }

      try {
        const ownerData = await getCurrentOwner()
        setOwner(ownerData)
      } catch {
        sessionStorage.removeItem('access_token')
        setOwner(null)
      } finally {
        setLoading(false)
      }
    }

    restoreSession()
  }, [])

  // Login
  const login = async (credentials) => {
    const data = await loginOwner(credentials)

    sessionStorage.setItem('access_token', data.access_token)
    setOwner(data.owner)

    return data.owner
  }

  // Initial owner registration
  const setupInitialOwner = async (ownerData) => {
    const data = await setupOwner(ownerData)

    sessionStorage.setItem('access_token', data.access_token)
    setOwner(data.owner)

    return data.owner
  }

  // Logout
  const logout = () => {
    sessionStorage.removeItem('access_token')
    setOwner(null)
  }

  const value = {
    owner,
    isAuthenticated: Boolean(owner),
    loading,
    login,
    setupInitialOwner,
    logout,
  }

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}

// Custom hook
export function useAuth() {
  const context = useContext(AuthContext)

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider')
  }

  return context
}