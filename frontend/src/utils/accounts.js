const MAX_PG_INT = 2147483647
const MAX_PRINCIPAL = 9999999999.99
const MIN_PRINCIPAL = 10000
const PRINCIPAL_STEP = 1000

export const getTodayDate = () => {
  const today = new Date()
  const year = today.getFullYear()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')

  return `${year}-${month}-${day}`
}

export const formatINR = (value) => {
  if (value === null || value === undefined || value === '') {
    return '—'
  }

  const numericValue = Number(value)
  if (!Number.isFinite(numericValue)) {
    return '—'
  }

  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(numericValue)
}

export const formatNumber = (value, maximumFractionDigits = 2) => {
  if (value === null || value === undefined || value === '') {
    return '—'
  }

  const numericValue = Number(value)
  if (!Number.isFinite(numericValue)) {
    return '—'
  }

  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits,
  }).format(numericValue)
}

export const formatReferenceNumber = (referenceYear, referenceNumber) => {
  if (
    referenceYear === null ||
    referenceYear === undefined ||
    referenceYear === '' ||
    referenceNumber === null ||
    referenceNumber === undefined ||
    referenceNumber === ''
  ) {
    return '—'
  }

  const year = Number(referenceYear)
  const number = Number(referenceNumber)

  if (
    !Number.isInteger(year) ||
    year <= 0 ||
    !Number.isInteger(number) ||
    number <= 0
  ) {
    return '—'
  }

  return `${year}/${String(number).padStart(3, '0')}`
}

export const formatDate = (dateValue) => {
  if (!dateValue) return '—'

  if (typeof dateValue === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateValue)) {
    const [year, month, day] = dateValue.split('-').map(Number)
    const localDate = new Date(year, month - 1, day)

    if (Number.isNaN(localDate.getTime())) return '—'

    return localDate.toLocaleDateString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    })
  }

  const date = new Date(dateValue)

  if (Number.isNaN(date.getTime())) return '—'

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export const getInitials = (name = '') =>
  name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('')

export const normalizeListResponse = (response, keys = []) => {
  if (Array.isArray(response)) return response

  for (const key of keys) {
    if (Array.isArray(response?.[key])) {
      return response[key]
    }
  }

  return Array.isArray(response?.items)
    ? response.items
    : Array.isArray(response?.data)
      ? response.data
      : []
}

const cleanValidationMessage = (msg = '') =>
  String(msg).replace(/^Value error,\s*/i, '').trim()

export const getErrorMessage = (error) => {
  if (!error) {
    return 'Something went wrong. Please try again.'
  }

  if (!error.response) {
    if (error.code === 'ECONNABORTED') {
      return 'Request timed out. Please check your connection and try again.'
    }
    return error.message && error.message !== 'Network Error'
      ? error.message
      : 'Unable to reach the server. Please check your network connection and try again.'
  }

  const { status, data } = error.response
  const detail = data?.detail

  if (status === 401) {
    return typeof detail === 'string' && detail
      ? `${detail} Please sign in again.`
      : 'Your session has expired or is unauthorized. Please sign in again.'
  }

  if (status === 403) {
    return typeof detail === 'string' && detail
      ? detail
      : 'You do not have permission to perform this action.'
  }

  if (status === 404) {
    return typeof detail === 'string' && detail
      ? detail
      : 'The requested account or record was not found.'
  }

  if (status === 409) {
    return typeof detail === 'string' && detail
      ? detail
      : 'This operation conflicts with the current account state.'
  }

  if (status === 422) {
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((item) => cleanValidationMessage(item?.msg || ''))
        .filter(Boolean)
        .join(' ')
    }
    if (typeof detail === 'string' && detail) {
      return cleanValidationMessage(detail)
    }
    return 'Please review the highlighted fields and try again.'
  }

  if (status === 400) {
    return typeof detail === 'string' && detail
      ? detail
      : 'Invalid request. Please check your input and try again.'
  }

  if (status >= 500) {
    return 'A server error occurred while processing your request. Please try again shortly.'
  }

  if (typeof detail === 'string' && detail) {
    return detail
  }

  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => cleanValidationMessage(item?.msg || ''))
      .filter(Boolean)
      .join(' ')
  }

  return data?.message || error.message || 'Something went wrong. Please try again.'
}

export const extract422FieldErrors = (error) => {
  const detail = error?.response?.data?.detail
  if (error?.response?.status !== 422 || !Array.isArray(detail)) {
    return {}
  }

  const fieldErrors = {}
  for (const item of detail) {
    const loc = Array.isArray(item?.loc) ? item.loc : []
    const fieldName = loc[loc.length - 1]
    if (typeof fieldName === 'string' && item?.msg) {
      fieldErrors[fieldName] = cleanValidationMessage(item.msg)
    }
  }
  return fieldErrors
}

const parseStrictWholeNumber = (rawValue) => {
  const trimmed = String(rawValue ?? '').trim()
  if (!trimmed) return { present: false, valid: false, value: NaN }
  if (!/^\d+$/.test(trimmed)) return { present: true, valid: false, value: NaN }

  const num = Number(trimmed)
  if (!Number.isSafeInteger(num)) return { present: true, valid: false, value: NaN }

  return { present: true, valid: true, value: num }
}

const parsePrincipalAmount = (rawValue) => {
  const trimmed = String(rawValue ?? '').trim()
  if (!trimmed) return { present: false, valid: false, value: NaN }
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) {
    return { present: true, valid: false, value: NaN }
  }

  const num = Number(trimmed)
  if (!Number.isFinite(num)) return { present: true, valid: false, value: NaN }

  return { present: true, valid: true, value: num }
}

export const calculateLoanPreview = (
  principalRaw,
  durationRaw,
  interestRateRaw,
) => {
  const principalParsed = parsePrincipalAmount(principalRaw)
  const durationParsed = parseStrictWholeNumber(durationRaw)
  const interestParsed = parseStrictWholeNumber(interestRateRaw)

  const validPrincipal =
    principalParsed.valid &&
    Number.isInteger(principalParsed.value) &&
    principalParsed.value >= MIN_PRINCIPAL &&
    principalParsed.value <= MAX_PRINCIPAL &&
    principalParsed.value % PRINCIPAL_STEP === 0

  const validDuration =
    durationParsed.valid &&
    durationParsed.value > 0 &&
    durationParsed.value <= MAX_PG_INT

  const validInterest =
    interestParsed.valid &&
    interestParsed.value >= 0 &&
    interestParsed.value <= 100

  const validDailyCollection =
    validPrincipal &&
    validDuration &&
    principalParsed.value % durationParsed.value === 0

  // Decimal-safe integer math: principal is a multiple of 1000, so principal / 100 is exact.
  const upfrontInterest =
    validPrincipal && validInterest
      ? (principalParsed.value / 100) * interestParsed.value
      : null

  const netHandover =
    validPrincipal && validInterest && upfrontInterest !== null
      ? principalParsed.value - upfrontInterest
      : null

  const dailyCollection = validDailyCollection
    ? principalParsed.value / durationParsed.value
    : null

  return {
    principalParsed,
    durationParsed,
    interestParsed,
    validPrincipal,
    validDuration,
    validInterest,
    validDailyCollection,
    principal: validPrincipal ? principalParsed.value : null,
    duration: validDuration ? durationParsed.value : null,
    interestRate: validInterest ? interestParsed.value : null,
    upfrontInterest,
    netHandover,
    dailyCollection,
  }
}

export const validateAccountCreateForm = (form, eligibleCustomers = []) => {
  const fieldErrors = {}
  const today = getTodayDate()

  if (!form.customer_id) {
    fieldErrors.customer_id = 'Please select an active customer.'
  } else if (
    eligibleCustomers.length > 0 &&
    !eligibleCustomers.some((c) => String(c.id) === String(form.customer_id))
  ) {
    fieldErrors.customer_id = 'Accounts can only be created for ACTIVE customers.'
  }

  let parsedAccountNumber = null
  if (form.assignment_method === 'MANUAL') {
    const accNumParsed = parseStrictWholeNumber(form.account_number)
    if (!accNumParsed.present) {
      fieldErrors.account_number = 'Account number is required for manual assignment.'
    } else if (!accNumParsed.valid || accNumParsed.value <= 0) {
      fieldErrors.account_number = 'Enter a valid positive whole number.'
    } else if (accNumParsed.value > MAX_PG_INT) {
      fieldErrors.account_number = `Account number cannot exceed ${MAX_PG_INT}.`
    } else {
      parsedAccountNumber = accNumParsed.value
    }
  }

  const preview = calculateLoanPreview(
    form.loan.principal_amount,
    form.loan.duration_days,
    form.loan.interest_rate,
  )

  if (!preview.principalParsed.present) {
    fieldErrors.principal_amount = 'Principal amount is required.'
  } else if (!preview.principalParsed.valid) {
    fieldErrors.principal_amount = 'Enter a valid numeric principal amount.'
  } else if (preview.principalParsed.value < MIN_PRINCIPAL) {
    fieldErrors.principal_amount = 'Principal amount must be at least ₹10,000.'
  } else if (preview.principalParsed.value > MAX_PRINCIPAL) {
    fieldErrors.principal_amount = 'Principal amount exceeds the maximum allowed limit.'
  } else if (preview.principalParsed.value % PRINCIPAL_STEP !== 0) {
    fieldErrors.principal_amount = 'Principal amount must be a multiple of ₹1,000.'
  }

  if (!preview.durationParsed.present) {
    fieldErrors.duration_days = 'Duration in days is required.'
  } else if (!preview.durationParsed.valid || preview.durationParsed.value <= 0) {
    fieldErrors.duration_days = 'Duration must be a positive whole number.'
  } else if (preview.durationParsed.value > MAX_PG_INT) {
    fieldErrors.duration_days = 'Duration exceeds the maximum allowed days.'
  } else if (preview.validPrincipal && !preview.validDailyCollection) {
    fieldErrors.duration_days =
      'Principal must divide evenly by duration for a whole-number daily collection.'
  }

  if (!preview.interestParsed.present) {
    fieldErrors.interest_rate = 'Interest rate is required.'
  } else if (
    !preview.interestParsed.valid ||
    preview.interestParsed.value < 0 ||
    preview.interestParsed.value > 100
  ) {
    fieldErrors.interest_rate = 'Interest rate must be a whole number between 0 and 100.'
  }

  if (!form.loan.disbursement_date) {
    fieldErrors.disbursement_date = 'Disbursement date is required.'
  } else if (!/^\d{4}-\d{2}-\d{2}$/.test(form.loan.disbursement_date)) {
    fieldErrors.disbursement_date = 'Enter a valid disbursement date.'
  } else if (form.loan.disbursement_date > today) {
    fieldErrors.disbursement_date = 'Disbursement date cannot be in the future.'
  }

  if (
    form.loan.disbursement_method &&
    form.loan.disbursement_method !== 'CASH' &&
    form.loan.disbursement_method !== 'UPI'
  ) {
    fieldErrors.disbursement_method = 'Disbursement method must be CASH or UPI.'
  }

  if (form.notes && form.notes.length > 1000) {
    fieldErrors.notes = 'Account notes cannot exceed 1000 characters.'
  }

  return {
    fieldErrors,
    isValid: Object.keys(fieldErrors).length === 0,
    preview,
    parsedAccountNumber,
  }
}

export const validateRenewalForm = (form) => {
  const fieldErrors = {}
  const today = getTodayDate()

  if (!form.disbursement_date) {
    fieldErrors.disbursement_date = 'New disbursement date is required.'
  } else if (!/^\d{4}-\d{2}-\d{2}$/.test(form.disbursement_date)) {
    fieldErrors.disbursement_date = 'Enter a valid disbursement date.'
  } else if (form.disbursement_date > today) {
    fieldErrors.disbursement_date = 'Disbursement date cannot be in the future.'
  }

  if (
    form.disbursement_method &&
    form.disbursement_method !== 'CASH' &&
    form.disbursement_method !== 'UPI'
  ) {
    fieldErrors.disbursement_method = 'Disbursement method must be CASH or UPI.'
  }

  if (form.notes && form.notes.length > 1000) {
    fieldErrors.notes = 'Notes cannot exceed 1000 characters.'
  }

  return {
    fieldErrors,
    isValid: Object.keys(fieldErrors).length === 0,
  }
}
