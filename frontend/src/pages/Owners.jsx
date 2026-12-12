import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowLeft,
  ShieldCheck,
  Users,
  UserPlus,
  UserRound,
  Mail,
  AtSign,
  LockKeyhole,
  Eye,
  EyeOff,
  CheckCircle2,
  XCircle,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'

import { useAuth } from '../context/useAuth'
import {
  getOwners,
  createOwner,
  updateOwnerStatus,
} from '../api/owners'


function Owners() {
  const { owner: currentOwner } = useAuth()
  const navigate = useNavigate()

  const [owners, setOwners] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [updatingOwnerId, setUpdatingOwnerId] = useState(null)
  const [showPassword, setShowPassword] = useState(false)

  const [formData, setFormData] = useState({
    full_name: '',
    username: '',
    email: '',
    password: '',
    confirm_password: '',
  })

  // Fetch owners
  const fetchOwners = async () => {
    try {
      setError('')
      const data = await getOwners()
      setOwners(data)
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        'Unable to load owners. Please try again.'
      )
    } finally {
      setLoading(false)
    }
  }

  // useEffect(() => {
  //   fetchOwners()
  // }, [])
  useEffect(() => {
  let isMounted = true

  getOwners()
    .then((data) => {
      if (isMounted) {
        setOwners(data)
      }
    })
    .catch((err) => {
      if (isMounted) {
        setError(
          err.response?.data?.detail ||
          'Unable to load owners. Please try again.'
        )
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

  // Handle form input
  const handleChange = (event) => {
    const { name, value } = event.target

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  // Reset form
  const resetForm = () => {
    setFormData({
      full_name: '',
      username: '',
      email: '',
      password: '',
      confirm_password: '',
    })

    setShowPassword(false)
  }

  // Add owner
  const handleCreateOwner = async (event) => {
    event.preventDefault()

    setError('')
    setSuccess('')

    if (formData.password !== formData.confirm_password) {
      setError('Passwords do not match.')
      return
    }

    try {
      setSubmitting(true)

      const newOwner = {
        full_name: formData.full_name.trim(),
        username: formData.username.trim(),
        email: formData.email.trim() || null,
        password: formData.password,
        confirm_password: formData.confirm_password,
      }

      await createOwner(newOwner)

      setSuccess('Owner account created successfully.')
      resetForm()
      setShowForm(false)

      await fetchOwners()

    } catch (err) {
      const detail = err.response?.data?.detail

      setError(
        typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
            ? detail.map((item) => item.msg).join(', ')
            : 'Unable to create owner. Please try again.'
      )
    } finally {
      setSubmitting(false)
    }
  }

  // Activate / deactivate owner
  const handleStatusChange = async (selectedOwner) => {
    const newStatus = !selectedOwner.is_active

    setError('')
    setSuccess('')

    try {
      setUpdatingOwnerId(selectedOwner.id)

      await updateOwnerStatus(selectedOwner.id, newStatus)

      setSuccess(
        `${selectedOwner.full_name}'s account has been ${
          newStatus ? 'activated' : 'deactivated'
        }.`
      )

      await fetchOwners()

    } catch (err) {
      setError(
        err.response?.data?.detail ||
        'Unable to update owner status.'
      )
    } finally {
      setUpdatingOwnerId(null)
    }
  }

  const activeOwners = owners.filter((item) => item.is_active).length
  const isLimitReached = owners.length >= 4

  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* Header */}
      <header className="border-b border-slate-800 bg-slate-900/40">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-5 sm:px-8">

          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/dashboard')}
              className="rounded-lg border border-slate-800 p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
              aria-label="Back to dashboard"
            >
              <ArrowLeft size={20} />
            </button>

            <div>
              <h1 className="text-xl font-bold sm:text-2xl">
                Owner Management
              </h1>

              <p className="mt-1 text-xs text-slate-500 sm:text-sm">
                Manage authorized application owners
              </p>
            </div>
          </div>

          <div className="hidden items-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-4 py-2 sm:flex">
            <ShieldCheck size={19} className="text-emerald-400" />

            <span className="text-sm text-slate-300">
              {currentOwner?.username}
            </span>
          </div>

        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-8 px-5 py-8 sm:px-8">

        {/* Summary cards */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">

          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-400">
                  Registered Owners
                </p>

                <h2 className="mt-2 text-3xl font-bold">
                  {owners.length}
                  <span className="text-lg text-slate-500"> / 4</span>
                </h2>
              </div>

              <div className="rounded-xl bg-blue-500/10 p-3 text-blue-400">
                <Users size={25} />
              </div>
            </div>

            <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-blue-400 transition-all"
                style={{ width: `${(owners.length / 4) * 100}%` }}
              />
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-400">
                  Active Owners
                </p>

                <h2 className="mt-2 text-3xl font-bold">
                  {activeOwners}
                </h2>
              </div>

              <div className="rounded-xl bg-emerald-500/10 p-3 text-emerald-400">
                <ShieldCheck size={25} />
              </div>
            </div>

            <p className="mt-4 text-xs text-slate-500">
              Owners currently authorized to access the application.
            </p>
          </div>

        </section>

        {/* Notifications */}
        {error && (
          <div className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
            <XCircle size={19} className="mt-0.5 shrink-0" />
            {error}
          </div>
        )}

        {success && (
          <div className="flex items-start gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-400">
            <CheckCircle2 size={19} className="mt-0.5 shrink-0" />
            {success}
          </div>
        )}

        {/* Owner directory heading */}
        <section>

          <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">

            <div>
              <h2 className="text-xl font-semibold">
                Owner Directory
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                View and manage registered application owners.
              </p>
            </div>

            <div className="flex gap-3">

              <button
                onClick={fetchOwners}
                disabled={loading}
                className="flex items-center gap-2 rounded-xl border border-slate-700 px-4 py-3 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw size={17} />
                Refresh
              </button>

              <button
                onClick={() => {
                  setError('')
                  setSuccess('')
                  setShowForm(!showForm)
                }}
                disabled={isLimitReached}
                className="flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <UserPlus size={18} />
                Add Owner
              </button>

            </div>

          </div>

          {/* Add owner form */}
          {showForm && (
            <div className="mb-6 rounded-2xl border border-emerald-500/20 bg-slate-900 p-5 sm:p-7">

              <div className="mb-6">
                <h3 className="text-lg font-semibold">
                  Create Owner Account
                </h3>

                <p className="mt-1 text-sm text-slate-500">
                  Register a new authorized application owner.
                </p>
              </div>

              <form
                onSubmit={handleCreateOwner}
                className="grid grid-cols-1 gap-5 sm:grid-cols-2"
              >

                {/* Full name */}
                <div>
                  <label className="mb-2 block text-sm text-slate-300">
                    Full Name *
                  </label>

                  <input
                    name="full_name"
                    value={formData.full_name}
                    onChange={handleChange}
                    required
                    minLength={2}
                    maxLength={100}
                    placeholder="Enter full name"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-white outline-none focus:border-emerald-500"
                  />
                </div>

                {/* Username */}
                <div>
                  <label className="mb-2 block text-sm text-slate-300">
                    Username *
                  </label>

                  <input
                    name="username"
                    value={formData.username}
                    onChange={handleChange}
                    required
                    minLength={3}
                    maxLength={50}
                    pattern="[a-zA-Z0-9_]+"
                    title="Use only letters, numbers and underscores."
                    placeholder="Choose a username"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-white outline-none focus:border-emerald-500"
                  />
                </div>

                {/* Email */}
                <div>
                  <label className="mb-2 block text-sm text-slate-300">
                    Email Address
                  </label>

                  <input
                    type="email"
                    name="email"
                    value={formData.email}
                    onChange={handleChange}
                    placeholder="Enter email address (optional)"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-white outline-none focus:border-emerald-500"
                  />
                </div>

                {/* Password */}
                <div>
                  <label className="mb-2 block text-sm text-slate-300">
                    Password *
                  </label>

                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      value={formData.password}
                      onChange={handleChange}
                      required
                      minLength={8}
                      maxLength={128}
                      autoComplete="new-password"
                      placeholder="Create password"
                      className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 pr-12 text-white outline-none focus:border-emerald-500"
                    />

                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white"
                      aria-label="Toggle password visibility"
                    >
                      {showPassword
                        ? <EyeOff size={19} />
                        : <Eye size={19} />
                      }
                    </button>
                  </div>
                </div>

                {/* Confirm password */}
                <div>
                  <label className="mb-2 block text-sm text-slate-300">
                    Confirm Password *
                  </label>

                  <input
                    type={showPassword ? 'text' : 'password'}
                    name="confirm_password"
                    value={formData.confirm_password}
                    onChange={handleChange}
                    required
                    minLength={8}
                    maxLength={128}
                    autoComplete="new-password"
                    placeholder="Confirm password"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-3 text-white outline-none focus:border-emerald-500"
                  />
                </div>

                {/* Form actions */}
                <div className="flex items-end gap-3">
                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
                  >
                    {submitting
                      ? <LoaderCircle size={18} className="animate-spin" />
                      : <UserPlus size={18} />
                    }

                    {submitting ? 'Creating...' : 'Create Owner'}
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setShowForm(false)
                      resetForm()
                    }}
                    className="rounded-xl border border-slate-700 px-5 py-3 text-slate-300 hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                </div>

              </form>
            </div>
          )}

          {/* Owner list */}
          <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900">

            {loading ? (
              <div className="flex items-center justify-center gap-3 p-12 text-slate-400">
                <LoaderCircle size={22} className="animate-spin" />
                Loading owners...
              </div>
            ) : owners.length === 0 ? (
              <div className="p-12 text-center text-slate-500">
                No owners found.
              </div>
            ) : (
              <div className="divide-y divide-slate-800">

                {owners.map((item) => {
                  const isCurrentOwner = item.id === currentOwner?.id
                  const isUpdating = updatingOwnerId === item.id

                  return (
                    <div
                      key={item.id}
                      className="flex flex-col gap-5 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6"
                    >

                      {/* Owner information */}
                      <div className="flex min-w-0 items-center gap-4">

                        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-emerald-500/10 text-emerald-400">
                          <UserRound size={23} />
                        </div>

                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="font-semibold text-white">
                              {item.full_name}
                            </h3>

                            {isCurrentOwner && (
                              <span className="rounded-full bg-blue-500/10 px-2.5 py-1 text-xs text-blue-400">
                                You
                              </span>
                            )}
                          </div>

                          <p className="mt-1 flex items-center gap-2 text-sm text-slate-400">
                            <AtSign size={14} />
                            {item.username}
                          </p>

                          {item.email && (
                            <p className="mt-1 flex items-center gap-2 break-all text-xs text-slate-500">
                              <Mail size={13} />
                              {item.email}
                            </p>
                          )}
                        </div>

                      </div>

                      {/* Status and actions */}
                      <div className="flex items-center justify-between gap-4 sm:justify-end">

                        <span className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-medium ${
                          item.is_active
                            ? 'bg-emerald-500/10 text-emerald-400'
                            : 'bg-red-500/10 text-red-400'
                        }`}>
                          <span className={`h-1.5 w-1.5 rounded-full ${
                            item.is_active
                              ? 'bg-emerald-400'
                              : 'bg-red-400'
                          }`} />

                          {item.is_active ? 'Active' : 'Inactive'}
                        </span>

                        <button
                          onClick={() => handleStatusChange(item)}
                          disabled={isCurrentOwner || isUpdating}
                          title={
                            isCurrentOwner
                              ? 'You cannot change your own account status.'
                              : item.is_active
                                ? 'Deactivate owner'
                                : 'Activate owner'
                          }
                          className={`min-w-28 rounded-lg border px-3 py-2 text-xs font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                            item.is_active
                              ? 'border-red-500/30 text-red-400 hover:bg-red-500/10'
                              : 'border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10'
                          }`}
                        >
                          {isUpdating
                            ? 'Updating...'
                            : item.is_active
                              ? 'Deactivate'
                              : 'Activate'
                          }
                        </button>

                      </div>

                    </div>
                  )
                })}

              </div>
            )}

          </div>

          {/* Limit information */}
          <div className="mt-5 flex items-start gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-4">
            <LockKeyhole size={18} className="mt-0.5 shrink-0 text-slate-500" />

            <p className="text-xs leading-relaxed text-slate-500">
              AnnaiFinance supports a maximum of four registered owners.
              Inactive owners also count towards this limit.
              Owner accounts cannot be deleted.
            </p>
          </div>

        </section>

      </main>
    </div>
  )
}

export default Owners