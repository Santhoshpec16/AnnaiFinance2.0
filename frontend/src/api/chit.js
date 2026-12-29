import api from './axios'

// Chit Groups
export const listChitGroups = async (status) => {
  const params = status ? { status } : undefined
  const response = await api.get('/chit/groups', { params })
  return response.data
}

export const getChitGroupDetail = async (groupId) => {
  const response = await api.get(`/chit/groups/${groupId}`)
  return response.data
}

export const createChitGroup = async (payload) => {
  const response = await api.post('/chit/groups', payload)
  return response.data
}

export const updateChitGroup = async (groupId, payload) => {
  const response = await api.patch(`/chit/groups/${groupId}`, payload)
  return response.data
}

export const activateChitGroup = async (groupId) => {
  const response = await api.post(`/chit/groups/${groupId}/activate`)
  return response.data
}

export const completeChitGroup = async (groupId) => {
  const response = await api.post(`/chit/groups/${groupId}/complete`)
  return response.data
}

// Chit Group Participants
export const addParticipantToGroup = async (groupId, payload) => {
  const response = await api.post(`/chit/groups/${groupId}/participants`, payload)
  return response.data
}

export const removeParticipantFromGroup = async (groupId, customerId) => {
  await api.delete(`/chit/groups/${groupId}/participants/${customerId}`)
}

// Chit Auctions
export const rescheduleChitAuction = async (groupId, cycleNumber, payload) => {
  const response = await api.patch(
    `/chit/groups/${groupId}/auctions/${cycleNumber}/reschedule`,
    payload
  )
  return response.data
}

export const completeChitAuction = async (groupId, cycleNumber, payload) => {
  const response = await api.post(
    `/chit/groups/${groupId}/auctions/${cycleNumber}/complete`,
    payload
  )
  return response.data
}

// Chit Accounts
export const getChitAccountDetail = async (accountId) => {
  const response = await api.get(`/chit/accounts/${accountId}`)
  return response.data
}

export const updateChitAccountNotes = async (accountId, notes) => {
  const response = await api.patch(`/chit/accounts/${accountId}/notes`, { notes })
  return response.data
}

// Chit Payments (Stage 4A)
export const recordChitPayment = async (payload) => {
  const response = await api.post('/chit/collections', payload)
  return response.data
}

export const listAccountChitCollections = async (accountId, params = {}) => {
  const response = await api.get(`/chit/accounts/${accountId}/collections`, { params })
  return response.data
}

export const listPeriodChitCollections = async (groupId, periodNumber, params = {}) => {
  const response = await api.get(
    `/chit/groups/${groupId}/periods/${periodNumber}/collections`,
    { params }
  )
  return response.data
}

export const getAccountPeriodSummary = async (accountId, periodNumber) => {
  const response = await api.get(
    `/chit/accounts/${accountId}/periods/${periodNumber}/summary`
  )
  return response.data
}

// Chit Leave & Attendance (Stage 4B)
export const markChitLeave = async (accountId, payload) => {
  const response = await api.post(`/chit/accounts/${accountId}/leave`, payload)
  return response.data
}

export const removeChitLeave = async (accountId, collectionDate) => {
  const response = await api.delete(`/chit/accounts/${accountId}/leave`, {
    params: { collection_date: collectionDate },
  })
  return response.data
}

export const getDailyChitAttendance = async (groupId, date) => {
  const response = await api.get(`/chit/groups/${groupId}/attendance`, {
    params: { date },
  })
  return response.data
}

export const getPeriodChitAttendance = async (groupId, periodNumber) => {
  const response = await api.get(
    `/chit/groups/${groupId}/periods/${periodNumber}/attendance`
  )
  return response.data
}

export const getPeriodPaymentSummary = async (groupId, periodNumber) => {
  const response = await api.get(
    `/chit/groups/${groupId}/periods/${periodNumber}/summary`
  )
  return response.data
}
