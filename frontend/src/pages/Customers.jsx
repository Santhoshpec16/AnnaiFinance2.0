import { useEffect, useMemo, useState } from 'react'
import {
  Search,
  Plus,
  Users,
  UserCheck,
  UserX,
  Ban,
  Eye,
  Pencil,
  X,
  RefreshCw,
  Phone,
  MapPin,
  CalendarDays,
  AlertCircle,
  CheckCircle2,
  ChevronDown,
} from 'lucide-react'

import {
  getCustomers,
  createCustomer,
  updateCustomer,
  updateCustomerStatus,
} from '../api/customers'
import AppLayout from '../components/layout/AppLayout'

const EMPTY_FORM = {
  full_name: '',
  mobile_number: '',
  alternate_mobile: '',
  address: '',
  area: '',
  reference_person: '',
  notes: '',
}

const STATUS_OPTIONS = ['ACTIVE', 'INACTIVE', 'BLOCKED']

const STATUS_STYLES = {
  ACTIVE: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  INACTIVE: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
  BLOCKED: 'bg-red-500/10 text-red-400 border-red-500/20',
}

const formatDate = (value) => {
  if (!value) return '—'

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return '—'

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

const getErrorMessage = (error) =>
  error.response?.data?.detail ||
  error.response?.data?.message ||
  error.message ||
  'Something went wrong. Please try again.'

function StatusBadge({ status }) {
  const normalizedStatus = status?.toUpperCase() || 'UNKNOWN'

  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
        STATUS_STYLES[normalizedStatus] ||
        'border-slate-600 bg-slate-700 text-slate-300'
      }`}
    >
      {normalizedStatus}
    </span>
  )
}

function SummaryCard({ title, count, icon: Icon, color }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <h3 className="mt-2 text-2xl font-bold text-white">{count}</h3>
        </div>

        <div className={`rounded-xl p-3 ${color}`}>
          <Icon size={22} />
        </div>
      </div>
    </div>
  )
}

function CustomerModal({
  mode,
  customer,
  onClose,
  onSubmit,
  loading,
}) {
  const [form, setForm] = useState(() => {
    if (mode === 'edit' && customer) {
      return {
        full_name: customer.full_name || '',
        mobile_number: customer.mobile_number || '',
        alternate_mobile: customer.alternate_mobile || '',
        address: customer.address || '',
        area: customer.area || '',
        reference_person: customer.reference_person || '',
        notes: customer.notes || '',
      }
    }

    return { ...EMPTY_FORM }
  })

  const [error, setError] = useState('')

  const handleChange = (event) => {
    const { name, value } = event.target

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')

    if (!form.full_name.trim()) {
      setError('Customer name is required.')
      return
    }

    if (!form.mobile_number.trim()) {
      setError('Mobile number is required.')
      return
    }

    if (!form.area.trim()) {
      setError('Area / locality is required.')
      return
    }

    try {
      await onSubmit({
        full_name: form.full_name.trim(),
        mobile_number: form.mobile_number.trim(),
        alternate_mobile: form.alternate_mobile.trim() || null,
        address: form.address.trim() || null,
        area: form.area.trim(),
        reference_person: form.reference_person.trim() || null,
        notes: form.notes.trim() || null,
      })
    } catch (submitError) {
      setError(getErrorMessage(submitError))
    }
  }

  const inputClass =
    'w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-600 focus:border-emerald-500'

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="sticky top-0 flex items-center justify-between border-b border-slate-800 bg-slate-900 px-6 py-5">
          <div>
            <h2 className="text-xl font-bold text-white">
              {mode === 'edit' ? 'Edit Customer' : 'Register Customer'}
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              {mode === 'edit'
                ? 'Update customer information'
                : 'Enter the customer details below'}
            </p>
          </div>

          <button
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X size={20} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5 p-6">
          {error && (
            <div className="flex items-center gap-2 rounded-xl border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
              <AlertCircle size={17} />
              {error}
            </div>
          )}

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Full Name <span className="text-red-400">*</span>
              </label>
              <input
                name="full_name"
                value={form.full_name}
                onChange={handleChange}
                placeholder="Enter customer name"
                maxLength={150}
                className={inputClass}
                required
              />
            </div>

            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Mobile Number <span className="text-red-400">*</span>
              </label>
              <input
                name="mobile_number"
                value={form.mobile_number}
                onChange={handleChange}
                placeholder="10-digit mobile number"
                maxLength={15}
                className={inputClass}
                required
              />
            </div>

            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Alternate Mobile
              </label>
              <input
                name="alternate_mobile"
                value={form.alternate_mobile}
                onChange={handleChange}
                placeholder="Optional"
                maxLength={15}
                className={inputClass}
              />
            </div>

            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Area / Locality <span className="text-red-400">*</span>
              </label>
              <input
                name="area"
                value={form.area}
                onChange={handleChange}
                placeholder="Enter area or locality"
                maxLength={150}
                className={inputClass}
                required
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-2 block text-sm text-slate-300">
                Address
              </label>
              <textarea
                name="address"
                value={form.address}
                onChange={handleChange}
                placeholder="Enter complete address"
                rows={2}
                className={inputClass}
              />
            </div>

            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Reference Person
              </label>
              <input
                name="reference_person"
                value={form.reference_person}
                onChange={handleChange}
                placeholder="Optional"
                className={inputClass}
              />
            </div>

            <div>
              <label className="mb-2 block text-sm text-slate-300">
                Notes
              </label>
              <input
                name="notes"
                value={form.notes}
                onChange={handleChange}
                placeholder="Additional information"
                className={inputClass}
              />
            </div>
          </div>

          <div className="flex justify-end gap-3 border-t border-slate-800 pt-5">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-5 py-3 text-sm text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={loading}
              className="rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading
                ? 'Saving...'
                : mode === 'edit'
                  ? 'Save Changes'
                  : 'Register Customer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function CustomerDetails({
  customer,
  onClose,
  onEdit,
  onStatusUpdate,
  updatingStatus,
  statusError,
  onClearStatusError,
}) {
  const [pendingStatus, setPendingStatus] = useState(customer?.status || 'ACTIVE')
  const [confirming, setConfirming] = useState(false)

  if (!customer) return null

  const hasPendingChange = pendingStatus !== customer.status

  const handleCancelConfirmation = () => {
    setConfirming(false)
    setPendingStatus(customer.status)
    onClearStatusError()
  }

  const handleConfirm = async () => {
    if (updatingStatus || !hasPendingChange) return
    const updated = await onStatusUpdate(customer, pendingStatus)
    if (updated) {
      setConfirming(false)
    }
  }

  const details = [
    ['Full Name', customer.full_name],
    ['Mobile Number', customer.mobile_number],
    ['Alternate Mobile', customer.alternate_mobile],
    ['Area / Locality', customer.area],
    ['Address', customer.address],
    ['Reference Person', customer.reference_person],
    ['Notes', customer.notes],
    ['Registered On', formatDate(customer.created_at)],
    ['Last Updated', formatDate(customer.updated_at)],
  ]

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4">
      <div className="my-auto w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 p-6">
          <div>
            <h2 className="text-xl font-bold text-white">Customer Details</h2>
            <p className="mt-1 text-sm text-slate-400">
              Customer information
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={updatingStatus}
            aria-label="Close customer details"
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-50"
          >
            <X size={20} />
          </button>
        </div>

        <div className="space-y-4 p-6">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-white">
              {customer.full_name}
            </h3>
            <StatusBadge status={customer.status} />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {details.map(([label, value]) => (
              <div key={label}>
                <p className="text-xs text-slate-500">{label}</p>
                <p className="mt-1 break-words text-sm text-slate-200">
                  {value || '—'}
                </p>
              </div>
            ))}
          </div>

          {/* Dedicated Customer Status section */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Customer Status
              </p>
              <StatusBadge status={customer.status} />
            </div>

            <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
              <select
                value={pendingStatus}
                disabled={updatingStatus || confirming}
                onChange={(event) => {
                  setPendingStatus(event.target.value)
                  onClearStatusError()
                }}
                aria-label="Select customer status"
                className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-sm text-white outline-none focus:border-emerald-500 disabled:opacity-60"
              >
                {STATUS_OPTIONS.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>

              {!confirming && (
                <button
                  type="button"
                  disabled={!hasPendingChange || updatingStatus}
                  onClick={() => {
                    onClearStatusError()
                    setConfirming(true)
                  }}
                  className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-sm font-semibold text-amber-300 transition hover:bg-amber-500/20 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Update Status
                </button>
              )}
            </div>

            {statusError && (
              <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                <AlertCircle size={15} className="mt-0.5 shrink-0" />
                <span>{statusError}</span>
              </div>
            )}

            {confirming && (
              <div className="space-y-3 rounded-xl border border-amber-500/40 bg-slate-900 p-3.5">
                <p className="text-xs leading-relaxed text-slate-200">
                  Change status for{' '}
                  <strong className="text-white">{customer.full_name}</strong>{' '}
                  from{' '}
                  <strong className="text-slate-100">{customer.status}</strong>{' '}
                  to{' '}
                  <strong className="text-amber-300">{pendingStatus}</strong>?
                </p>

                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    disabled={updatingStatus}
                    onClick={handleCancelConfirmation}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={updatingStatus}
                    onClick={handleConfirm}
                    className="rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {updatingStatus ? 'Updating...' : 'Confirm'}
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="flex justify-end border-t border-slate-800 pt-5">
            <button
              type="button"
              onClick={() => onEdit(customer)}
              disabled={updatingStatus}
              className="flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
            >
              <Pencil size={16} />
              Edit Customer
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Customers() {
  const [customers, setCustomers] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [pageError, setPageError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')

  const [modalMode, setModalMode] = useState(null)
  const [selectedCustomer, setSelectedCustomer] = useState(null)
  const [detailsCustomer, setDetailsCustomer] = useState(null)
  const [updatingStatus, setUpdatingStatus] = useState(false)
  const [statusError, setStatusError] = useState('')

  const loadCustomers = async () => {
    setLoading(true)
    setPageError('')

    try {
      const response = await getCustomers()

      const data = Array.isArray(response)
        ? response
        : response?.items || response?.customers || []

      setCustomers(data)
    } catch (error) {
      setPageError(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let isMounted = true

    getCustomers()
      .then((response) => {
        const data = Array.isArray(response)
          ? response
          : response?.items || response?.customers || []

        if (isMounted) {
          setCustomers(data)
        }
      })
      .catch((error) => {
        if (isMounted) {
          setPageError(getErrorMessage(error))
        }
      })
      .finally(() => {
        if (isMounted) {
          setLoading(false)
        }
      })

    return () => {
      isMounted = false
    }
  }, [])

  const summary = useMemo(() => ({
    total: customers.length,
    active: customers.filter(
      (customer) => customer.status === 'ACTIVE'
    ).length,
    inactive: customers.filter(
      (customer) => customer.status === 'INACTIVE'
    ).length,
    blocked: customers.filter(
      (customer) => customer.status === 'BLOCKED'
    ).length,
  }), [customers])

  const filteredCustomers = useMemo(() => {
    const query = search.trim().toLowerCase()

    return customers.filter((customer) => {
      const matchesSearch =
        !query ||
        customer.full_name?.toLowerCase().includes(query) ||
        customer.mobile_number?.toLowerCase().includes(query)

      const matchesStatus =
        statusFilter === 'ALL' ||
        customer.status === statusFilter

      return matchesSearch && matchesStatus
    })
  }, [customers, search, statusFilter])

  const openCreateModal = () => {
    setSelectedCustomer(null)
    setModalMode('create')
  }

  const openEditModal = (customer) => {
    setDetailsCustomer(null)
    setSelectedCustomer(customer)
    setModalMode('edit')
  }

  const closeModal = () => {
    setModalMode(null)
    setSelectedCustomer(null)
  }

  const handleSubmit = async (customerData) => {
    setSaving(true)
    setSuccessMessage('')

    try {
      if (modalMode === 'edit') {
        await updateCustomer(selectedCustomer.id, customerData)
        setSuccessMessage('Customer details updated successfully.')
      } else {
        await createCustomer(customerData)
        setSuccessMessage('Customer registered successfully.')
      }

      closeModal()
      await loadCustomers()
    } finally {
      setSaving(false)
    }
  }

  const handleStatusChange = async (customer, status) => {
    if (updatingStatus || status === customer.status) {
      return false
    }

    setPageError('')
    setSuccessMessage('')
    setStatusError('')

    try {
      setUpdatingStatus(true)
      const updatedCustomer = await updateCustomerStatus(customer.id, status)
      const resolvedCustomer =
        updatedCustomer && updatedCustomer.id
          ? updatedCustomer
          : { ...customer, status }

      setCustomers((prev) =>
        prev.map((item) =>
          item.id === customer.id ? resolvedCustomer : item,
        ),
      )
      setDetailsCustomer((prev) =>
        prev && prev.id === customer.id ? resolvedCustomer : prev,
      )
      setSuccessMessage(
        `${customer.full_name} status updated from ${customer.status} to ${status}.`,
      )
      await loadCustomers()
      return true
    } catch (error) {
      setStatusError(getErrorMessage(error))
      return false
    } finally {
      setUpdatingStatus(false)
    }
  }

  return (
    <AppLayout>
      <div className="space-y-7">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
            Customer Management
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Register, manage and maintain customer records.
          </p>
        </div>

        <button
          onClick={openCreateModal}
          className="flex items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
        >
          <Plus size={18} />
          Add Customer
        </button>
      </div>

      {/* Notifications */}
      {pageError && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
          <div className="flex items-center gap-2">
            <AlertCircle size={18} />
            {pageError}
          </div>
          <button onClick={() => setPageError('')}>
            <X size={17} />
          </button>
        </div>
      )}

      {successMessage && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-4 text-sm text-emerald-400">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={18} />
            {successMessage}
          </div>
          <button onClick={() => setSuccessMessage('')}>
            <X size={17} />
          </button>
        </div>
      )}

      {/* Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          title="Total Customers"
          count={summary.total}
          icon={Users}
          color="bg-blue-500/10 text-blue-400"
        />

        <SummaryCard
          title="Active Customers"
          count={summary.active}
          icon={UserCheck}
          color="bg-emerald-500/10 text-emerald-400"
        />

        <SummaryCard
          title="Inactive Customers"
          count={summary.inactive}
          icon={UserX}
          color="bg-amber-500/10 text-amber-400"
        />

        <SummaryCard
          title="Blocked Customers"
          count={summary.blocked}
          icon={Ban}
          color="bg-red-500/10 text-red-400"
        />
      </div>

      {/* Customer Directory */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">
        <div className="flex flex-col gap-4 border-b border-slate-800 p-5 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Customer Directory
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              {filteredCustomers.length} customer(s) found
            </p>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="relative">
              <Search
                size={18}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search name or mobile"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-3 pl-10 pr-4 text-sm text-white outline-none focus:border-emerald-500 sm:w-64"
              />
            </div>

            <div className="relative">
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                className="w-full appearance-none rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 pr-10 text-sm text-slate-300 outline-none focus:border-emerald-500 sm:w-44"
              >
                <option value="ALL">All Statuses</option>
                {STATUS_OPTIONS.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
              <ChevronDown
                size={16}
                className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
            </div>

            <button
              onClick={loadCustomers}
              disabled={loading}
              title="Refresh customers"
              className="flex items-center justify-center rounded-xl border border-slate-700 px-4 py-3 text-slate-300 hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw
                size={17}
                className={loading ? 'animate-spin' : ''}
              />
            </button>
          </div>
        </div>

        {/* Table */}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[850px] text-left">
            <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-6 py-4 font-medium">Customer</th>
                <th className="px-6 py-4 font-medium">Mobile</th>
                <th className="px-6 py-4 font-medium">Area</th>
                <th className="px-6 py-4 font-medium">Registered</th>
                <th className="px-6 py-4 font-medium">Status</th>
                <th className="px-6 py-4 text-right font-medium">Actions</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-800">
              {loading ? (
                <tr>
                  <td colSpan="6" className="px-6 py-14 text-center text-slate-400">
                    Loading customers...
                  </td>
                </tr>
              ) : filteredCustomers.length === 0 ? (
                <tr>
                  <td colSpan="6" className="px-6 py-14 text-center">
                    <Users
                      size={32}
                      className="mx-auto mb-3 text-slate-600"
                    />
                    <p className="font-medium text-slate-300">
                      No customers found
                    </p>
                    <p className="mt-1 text-sm text-slate-500">
                      Try changing your search or register a new customer.
                    </p>
                  </td>
                </tr>
              ) : (
                filteredCustomers.map((customer) => (
                  <tr
                    key={customer.id}
                    className="transition hover:bg-slate-800/40"
                  >
                    <td className="px-6 py-4">
                      <div className="font-medium text-white">
                        {customer.full_name}
                      </div>
                    </td>

                    <td className="px-6 py-4 text-sm text-slate-300">
                      <span className="flex items-center gap-2">
                        <Phone size={14} className="text-slate-500" />
                        {customer.mobile_number}
                      </span>
                    </td>

                    <td className="px-6 py-4 text-sm text-slate-300">
                      <span className="flex items-center gap-2">
                        <MapPin size={14} className="text-slate-500" />
                        {customer.area}
                      </span>
                    </td>

                    <td className="px-6 py-4 text-sm text-slate-400">
                      <span className="flex items-center gap-2">
                        <CalendarDays size={14} className="text-slate-500" />
                        {formatDate(customer.created_at)}
                      </span>
                    </td>

                    <td className="px-6 py-4">
                      <StatusBadge status={customer.status} />
                    </td>

                    <td className="px-6 py-4">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => setDetailsCustomer(customer)}
                          title="View details"
                          className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
                        >
                          <Eye size={17} />
                        </button>

                        <button
                          onClick={() => openEditModal(customer)}
                          title="Edit customer"
                          className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-emerald-400"
                        >
                          <Pencil size={17} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modals */}
      {modalMode && (
        <CustomerModal
          key={`${modalMode}-${selectedCustomer?.id || 'new'}`}
          mode={modalMode}
          customer={selectedCustomer}
          onClose={closeModal}
          onSubmit={handleSubmit}
          loading={saving}
        />
      )}

      {detailsCustomer && (
        <CustomerDetails
          key={detailsCustomer.id}
          customer={detailsCustomer}
          onClose={() => {
            if (!updatingStatus) {
              setStatusError('')
              setDetailsCustomer(null)
            }
          }}
          onEdit={(customer) => {
            setStatusError('')
            openEditModal(customer)
          }}
          onStatusUpdate={handleStatusChange}
          updatingStatus={updatingStatus}
          statusError={statusError}
          onClearStatusError={() => setStatusError('')}
        />
      )}
      </div>
    </AppLayout>
  )
}