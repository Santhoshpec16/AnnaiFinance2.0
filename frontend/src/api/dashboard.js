import api from './axios'

// Fetch Home Dashboard summary KPIs, closure preview, and recent activity
export const getDashboardSummary = async (asOfDate) => {
  const params = {}
  if (asOfDate) {
    params.as_of_date = asOfDate
  }
  const response = await api.get('/dashboard/summary', { params })
  return response.data
}
