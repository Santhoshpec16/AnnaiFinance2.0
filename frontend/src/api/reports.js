import api from './axios'

// Report 1 — Daily Collection Report
export const getDailyCollection = async (collectionDate) => {
  const params = {}
  if (collectionDate) {
    params.collection_date = collectionDate
  }
  const response = await api.get('/reports/daily-collection', { params })
  return response.data
}

// Report 2 — Accounts Leading to Closure
export const getClosureLeaderboard = async ({ search, band } = {}) => {
  const params = {}
  if (search && search.trim()) {
    params.search = search.trim()
  }
  if (band && band !== 'ALL') {
    params.band = band
  }
  const response = await api.get('/reports/closure-leaderboard', { params })
  return response.data
}

// Report 3 — Daily Customer Leave List
export const getDailyLeaves = async (leaveDate) => {
  const params = {}
  if (leaveDate) {
    params.leave_date = leaveDate
  }
  const response = await api.get('/reports/daily-leaves', { params })
  return response.data
}

// Report 4 — Monthly Loan Lending Registry
export const getLendingRegistry = async ({ month, search } = {}) => {
  const params = {}
  if (month) {
    params.month = month
  }
  if (search && search.trim()) {
    params.search = search.trim()
  }
  const response = await api.get('/reports/lending-registry', { params })
  return response.data
}

// Report 5 — Weekly & Monthly Customer Payment Records
export const getPaymentRecords = async ({
  view = 'CUSTOMER',
  period = 'CURRENT_WEEK',
  from_date,
  to_date,
  search,
} = {}) => {
  const params = { view, period }
  if (period === 'CUSTOM') {
    if (from_date) params.from_date = from_date
    if (to_date) params.to_date = to_date
  }
  if (search && search.trim()) {
    params.search = search.trim()
  }
  const response = await api.get('/reports/payment-records', { params })
  return response.data
}

// Report 6 — Monthly Account Payment Attendance
export const getMonthlyAttendance = async ({ month, search } = {}) => {
  const params = {}
  if (month) {
    params.month = month
  }
  if (search && search.trim()) {
    params.search = search.trim()
  }
  const response = await api.get('/reports/monthly-attendance', { params })
  return response.data
}

const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

const formatMonthForFilename = (monthStr) => {
  if (!monthStr || !/^\d{4}-\d{2}$/.test(monthStr)) return monthStr || 'report'
  const [year, monthNum] = monthStr.split('-')
  const name = MONTH_NAMES[Number(monthNum) - 1] || monthNum
  return `${name}_${year}`
}

const extractFilename = (headers, fallback) => {
  const disposition =
    headers?.['content-disposition'] || headers?.['Content-Disposition'] || ''
  const match = disposition.match(/filename="?([^"]+)"?/i)
  return match?.[1] || fallback
}

const triggerBlobDownload = (blobData, filename) => {
  const url = window.URL.createObjectURL(
    new Blob([blobData], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }),
  )
  const link = document.createElement('a')
  link.href = url
  link.setAttribute('download', filename)
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

export const downloadDailyCollectionExcel = async (collectionDate) => {
  const params = {}
  if (collectionDate) params.collection_date = collectionDate
  const response = await api.get('/reports/daily-collection/export', {
    params,
    responseType: 'blob',
  })
  const fallback = `Annai_Daily_Collection_${collectionDate || 'report'}.xlsx`
  triggerBlobDownload(
    response.data,
    extractFilename(response.headers, fallback),
  )
}

export const downloadMonthlyAttendanceExcel = async ({ month, search } = {}) => {
  const params = {}
  if (month) params.month = month
  if (search && search.trim()) params.search = search.trim()
  const response = await api.get('/reports/monthly-attendance/export', {
    params,
    responseType: 'blob',
  })
  const fallback = `Annai_Monthly_Attendance_${formatMonthForFilename(month)}.xlsx`
  triggerBlobDownload(
    response.data,
    extractFilename(response.headers, fallback),
  )
}

export const downloadLendingRegistryExcel = async ({ month, search } = {}) => {
  const params = {}
  if (month) params.month = month
  if (search && search.trim()) params.search = search.trim()
  const response = await api.get('/reports/lending-registry/export', {
    params,
    responseType: 'blob',
  })
  const fallback = `Annai_Monthly_Lendings_${formatMonthForFilename(month)}.xlsx`
  triggerBlobDownload(
    response.data,
    extractFilename(response.headers, fallback),
  )
}
