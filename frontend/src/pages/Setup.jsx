import { useState } from 'react'
import { Navigate, Link, useNavigate } from 'react-router-dom'
import {
  Eye,
  EyeOff,
  Wallet,
  UserRound,
  Mail,
  LockKeyhole,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

function Setup() {
  const navigate = useNavigate()
  const { setupInitialOwner, isAuthenticated } = useAuth()

  const [form, setForm] = useState({
    full_name: '',
    username: '',
    email: '',
    password: '',
    confirm_password: '',
  })

  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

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

    if (
      !form.full_name.trim() ||
      !form.username.trim() ||
      !form.password ||
      !form.confirm_password
    ) {
      setError('Please fill in all required fields.')
      return
    }

    if (form.full_name.trim().length < 2) {
      setError('Full name must contain at least 2 characters.')
      return
    }

    if (!/^[a-zA-Z0-9_]{3,50}$/.test(form.username)) {
      setError('Username must contain 3–50 letters, numbers or underscores.')
      return
    }

    if (form.password.length < 8 || form.password.length > 128) {
      setError('Password must contain 8–128 characters.')
      return
    }

    if (form.password !== form.confirm_password) {
      setError('Passwords do not match.')
      return
    }

    try {
      setLoading(true)

      await setupInitialOwner({
        full_name: form.full_name.trim(),
        username: form.username.trim(),
        email: form.email.trim() || null,
        password: form.password,
        confirm_password: form.confirm_password,
      })

      navigate('/dashboard', { replace: true })
    } catch (err) {
      const detail = err.response?.data?.detail

      if (typeof detail === 'string') {
        setError(detail)
      } else {
        setError('Unable to complete registration. Please try again.')
      }
    } finally {
      setLoading(false)
    }
  }

  const inputClass =
    'w-full bg-slate-900 border border-slate-800 rounded-xl py-3.5 pl-12 pr-4 text-white placeholder:text-slate-600 outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500'

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-6">

      <div className="w-full max-w-lg">

        <div className="flex justify-center items-center gap-3 mb-8">
          <div className="bg-emerald-500 p-3 rounded-xl">
            <Wallet size={27} className="text-white" />
          </div>

          <div>
            <h1 className="text-xl font-bold text-white">
              AnnaiFinance
            </h1>
            <p className="text-xs text-slate-400">
              Financial Management System
            </p>
          </div>
        </div>

        <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-8">

          <div className="mb-8">
            <p className="text-emerald-400 text-sm font-semibold mb-2">
              INITIAL APPLICATION SETUP
            </p>

            <h2 className="text-2xl font-bold text-white">
              Create Owner Account
            </h2>

            <p className="text-slate-400 text-sm mt-2">
              Register the first authorized owner of AnnaiFinance.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">

            {/* Full name */}
            <div>
              <label className="block text-sm text-slate-300 mb-2">
                Full Name *
              </label>

              <div className="relative">
                <UserRound
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  name="full_name"
                  value={form.full_name}
                  onChange={handleChange}
                  placeholder="Enter full name"
                  className={inputClass}
                />
              </div>
            </div>

            {/* Username */}
            <div>
              <label className="block text-sm text-slate-300 mb-2">
                Username *
              </label>

              <div className="relative">
                <UserRound
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  name="username"
                  value={form.username}
                  onChange={handleChange}
                  placeholder="Choose a username"
                  autoComplete="username"
                  className={inputClass}
                />
              </div>
            </div>

            {/* Email */}
            <div>
              <label className="block text-sm text-slate-300 mb-2">
                Email Address (Optional)
              </label>

              <div className="relative">
                <Mail
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  type="email"
                  name="email"
                  value={form.email}
                  onChange={handleChange}
                  placeholder="Enter email address"
                  autoComplete="email"
                  className={inputClass}
                />
              </div>
            </div>

            {/* Password */}
            <div>
              <label className="block text-sm text-slate-300 mb-2">
                Password *
              </label>

              <div className="relative">
                <LockKeyhole
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  value={form.password}
                  onChange={handleChange}
                  placeholder="Create a password"
                  autoComplete="new-password"
                  className={`${inputClass} pr-12`}
                />

                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-500"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                </button>
              </div>
            </div>

            {/* Confirm password */}
            <div>
              <label className="block text-sm text-slate-300 mb-2">
                Confirm Password *
              </label>

              <div className="relative">
                <LockKeyhole
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  type={showConfirmPassword ? 'text' : 'password'}
                  name="confirm_password"
                  value={form.confirm_password}
                  onChange={handleChange}
                  placeholder="Confirm your password"
                  autoComplete="new-password"
                  className={`${inputClass} pr-12`}
                />

                <button
                  type="button"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-500"
                  aria-label="Toggle confirm password visibility"
                >
                  {showConfirmPassword
                    ? <EyeOff size={19} />
                    : <Eye size={19} />
                  }
                </button>
              </div>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/30 text-red-400 rounded-xl p-3 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-emerald-500 hover:bg-emerald-400 disabled:opacity-60 text-slate-950 font-bold py-3.5 rounded-xl transition"
            >
              {loading ? 'Creating account...' : 'Create Owner Account'}
            </button>

          </form>

          <div className="mt-7 text-center">
            <Link
              to="/login"
              className="text-sm text-emerald-400 hover:text-emerald-300"
            >
              Back to Login
            </Link>
          </div>

        </div>

        <p className="text-center text-slate-600 text-xs mt-6">
          Authorized personnel only.
        </p>

      </div>
    </div>
  )
}

export default Setup