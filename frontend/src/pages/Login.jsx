import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Eye, EyeOff, LockKeyhole, UserRound, Wallet } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

function Login() {
  const navigate = useNavigate()
  const { login, isAuthenticated } = useAuth()

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')

    if (!username.trim() || !password) {
      setError('Please enter your username and password.')
      return
    }

    try {
      setLoading(true)

      await login({
        username: username.trim(),
        password,
      })

      navigate('/dashboard', { replace: true })
    } catch (err) {
      const message = err.response?.data?.detail

      setError(
        typeof message === 'string'
          ? message
          : 'Unable to connect to the server. Please try again.'
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 flex">

      {/* Left branding section */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-between p-14 text-white bg-gradient-to-br from-slate-900 via-slate-950 to-emerald-950">

        <div className="flex items-center gap-3">
          <div className="bg-emerald-500 p-3 rounded-xl">
            <Wallet size={26} className="text-white" />
          </div>

          <div>
            <h1 className="text-xl font-bold tracking-wide">
              AnnaiFinance
            </h1>
            <p className="text-xs text-slate-400">
              Financial Management System
            </p>
          </div>
        </div>

        <div className="max-w-lg">
          <p className="text-emerald-400 text-sm font-semibold tracking-widest uppercase mb-5">
            Manage. Track. Grow.
          </p>

          <h2 className="text-5xl font-bold leading-tight">
            Your business.
            <br />
            Your finances.
            <br />
            <span className="text-emerald-400">
              Under control.
            </span>
          </h2>

          <p className="text-slate-400 mt-7 text-lg leading-relaxed">
            A centralized platform to manage customers,
            accounts, lending operations and daily collections.
          </p>
        </div>

        <p className="text-slate-500 text-sm">
          © 2026 AnnaiFinance. All rights reserved.
        </p>

      </div>

      {/* Right login section */}
      <div className="flex-1 flex items-center justify-center p-6">

        <div className="w-full max-w-md">

          {/* Mobile branding */}
          <div className="lg:hidden flex justify-center mb-10">
            <div className="flex items-center gap-3 text-white">
              <div className="bg-emerald-500 p-3 rounded-xl">
                <Wallet size={25} />
              </div>

              <h1 className="text-xl font-bold">
                AnnaiFinance
              </h1>
            </div>
          </div>

          <div className="mb-9">
            <p className="text-emerald-400 font-semibold text-sm mb-3">
              WELCOME BACK
            </p>

            <h2 className="text-3xl font-bold text-white">
              Sign in to your account
            </h2>

            <p className="text-slate-400 mt-3">
              Enter your credentials to access AnnaiFinance.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">

            {/* Username */}
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">
                Username
              </label>

              <div className="relative">
                <UserRound
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter your username"
                  autoComplete="username"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl py-3.5 pl-12 pr-4 text-white placeholder:text-slate-600 outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition"
                />
              </div>
            </div>

            {/* Password */}
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">
                Password
              </label>

              <div className="relative">
                <LockKeyhole
                  size={19}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl py-3.5 pl-12 pr-12 text-white placeholder:text-slate-600 outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition"
                />

                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword
                    ? <EyeOff size={19} />
                    : <Eye size={19} />
                  }
                </button>
              </div>
            </div>

            {/* Error message */}
            {error && (
              <div className="bg-red-500/10 border border-red-500/30 text-red-400 rounded-xl p-3 text-sm">
                {error}
              </div>
            )}

            {/* Login button */}
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-emerald-500 hover:bg-emerald-400 disabled:opacity-60 disabled:cursor-not-allowed text-slate-950 font-bold py-3.5 rounded-xl transition duration-200"
            >
              {loading ? 'Signing in...' : 'Sign In'}
            </button>

          </form>

          <div className="mt-8 text-center">
            <p className="text-slate-500 text-sm">
              First-time application setup?{' '}
              <Link
                to="/setup"
                className="text-emerald-400 hover:text-emerald-300 font-semibold"
              >
                Register initial owner
              </Link>
            </p>
          </div>

          <div className="mt-12 text-center">
            <p className="text-slate-600 text-xs">
              Authorized personnel only.
            </p>
          </div>

        </div>
      </div>
    </div>
  )
}

export default Login