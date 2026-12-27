import {
  formatDate,
  formatINR,
  formatReferenceNumber,
  getErrorMessage,
  getTodayDate,
} from './accounts'

export { formatDate, formatINR, formatReferenceNumber, getErrorMessage, getTodayDate }

export const getCurrentMonth = () => {
  const today = getTodayDate()
  return today.slice(0, 7)
}

export const formatPaymentMethod = (method) => {
  const normalized = String(method || '').toUpperCase()
  if (normalized === 'UPI') return 'GPay'
  if (normalized === 'CASH') return 'Cash'
  return method || '—'
}

export const formatTimeIST = (value) => {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '—'
  return parsed.toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export const formatDateTimeIST = (value) => {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '—'
  return parsed.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export const CLOSURE_BAND_CONFIG = {
  READY_FOR_CLOSURE: {
    label: 'Ready for Closure',
    range: '0 balance',
    className:
      'border-emerald-400/50 bg-emerald-500/20 text-emerald-300',
  },
  RED: {
    label: '0–5 days',
    range: '0–5 days',
    className: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  },
  YELLOW: {
    label: '6–10 days',
    range: '6–10 days',
    className: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  },
  GREEN: {
    label: '11–15 days',
    range: '11–15 days',
    className: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  },
  GREY: {
    label: '16+ days',
    range: '16+ days',
    className: 'border-slate-600 bg-slate-800 text-slate-300',
  },
}

export const formatINRCompact = (value) => {
  if (value === null || value === undefined || value === '') return ''
  const num = Number(value)
  if (!Number.isFinite(num)) return ''
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: num % 1 === 0 ? 0 : 2,
  }).format(num)
}
