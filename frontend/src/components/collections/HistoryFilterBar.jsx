import { AlertCircle, CalendarDays, Filter, RotateCcw } from 'lucide-react'

import { ALL_PAYMENT_METHODS } from '../../utils/collectionHistory'

export default function HistoryFilterBar({
  fromDate,
  toDate,
  paymentMethod,
  dateRangeError,
  onFromDateChange,
  onToDateChange,
  onPaymentMethodChange,
  onClearFilters,
}) {
  const hasActiveFilters =
    Boolean(fromDate) ||
    Boolean(toDate) ||
    paymentMethod !== ALL_PAYMENT_METHODS

  return (
    <section
      aria-label="Collection history filters"
      className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:p-5"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-800 text-emerald-400">
            <Filter size={15} />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">Filters</h2>
            <p className="text-xs text-slate-400">
              Filter by collection date range and payment method
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onClearFilters}
          disabled={!hasActiveFilters}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45"
        >
          <RotateCcw size={13} />
          Clear Filters
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <label
            htmlFor="history-from-date"
            className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-400"
          >
            <CalendarDays size={13} className="text-slate-500" />
            <span>Collection Date From</span>
          </label>
          <input
            id="history-from-date"
            type="date"
            value={fromDate}
            onChange={(event) => onFromDateChange(event.target.value)}
            className={`w-full rounded-xl border bg-slate-950/70 px-3.5 py-2.5 text-sm text-white transition outline-none ${
              dateRangeError
                ? 'border-rose-500/60 focus:border-rose-400'
                : 'border-slate-700 focus:border-emerald-500'
            }`}
          />
        </div>

        <div>
          <label
            htmlFor="history-to-date"
            className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-400"
          >
            <CalendarDays size={13} className="text-slate-500" />
            <span>Collection Date To</span>
          </label>
          <input
            id="history-to-date"
            type="date"
            value={toDate}
            onChange={(event) => onToDateChange(event.target.value)}
            className={`w-full rounded-xl border bg-slate-950/70 px-3.5 py-2.5 text-sm text-white transition outline-none ${
              dateRangeError
                ? 'border-rose-500/60 focus:border-rose-400'
                : 'border-slate-700 focus:border-emerald-500'
            }`}
          />
        </div>

        <div className="sm:col-span-2 lg:col-span-1">
          <label
            htmlFor="history-payment-method"
            className="mb-1.5 block text-xs font-medium text-slate-400"
          >
            Payment Method
          </label>
          <select
            id="history-payment-method"
            value={paymentMethod}
            onChange={(event) => onPaymentMethodChange(event.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white transition outline-none focus:border-emerald-500"
          >
            <option value={ALL_PAYMENT_METHODS}>All Methods</option>
            <option value="CASH">Cash</option>
            <option value="UPI">GPay</option>
          </select>
        </div>
      </div>

      {dateRangeError && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200"
        >
          <AlertCircle size={15} className="mt-0.5 shrink-0 text-rose-400" />
          <span>{dateRangeError}</span>
        </div>
      )}
    </section>
  )
}
