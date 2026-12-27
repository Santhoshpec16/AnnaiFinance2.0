import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  CalendarX2,
  ClipboardList,
  ReceiptIndianRupee,
  TrendingUp,
} from 'lucide-react'
import AppLayout from '../components/layout/AppLayout'
import { PageHeader } from '../components/common/ReportUi'

const REPORT_CARDS = [
  {
    title: 'Daily Collection Report',
    description:
      'Customer-wise collection events with Cash, GPay, and final collected amounts.',
    path: '/reports/daily-collection',
    icon: ReceiptIndianRupee,
    color: 'text-emerald-400',
  },
  {
    title: 'Accounts Leading to Closure',
    description:
      'Accounts ranked by remaining collection days, color status, and ready-for-closure status.',
    path: '/reports/closure-leaderboard',
    icon: TrendingUp,
    color: 'text-amber-400',
  },
  {
    title: 'Daily Customer Leave List',
    description:
      'Full-customer and individual account leaves with reasons for any selected date.',
    path: '/reports/daily-leaves',
    icon: CalendarX2,
    color: 'text-rose-400',
  },
  {
    title: 'Monthly Loan Lending Registry',
    description:
      'Digital loan issuing book showing disbursements, interest, net handover, and reference numbers.',
    path: '/reports/lending-registry',
    icon: BookOpen,
    color: 'text-indigo-400',
  },
  {
    title: 'Weekly & Monthly Payment Records',
    description:
      'Customer-wise and account-wise daily totals across Mon–Sun weeks, months, or custom ranges.',
    path: '/reports/payment-records',
    icon: CalendarClock,
    color: 'text-sky-400',
  },
  {
    title: 'Monthly Account Payment Attendance',
    description:
      'Calendar-day attendance register with aggregated daily collections and leave markers.',
    path: '/reports/monthly-attendance',
    icon: ClipboardList,
    color: 'text-cyan-400',
  },
]

export default function Reports() {
  return (
    <AppLayout>
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Operational Reports"
          description="Select a report to view daily collections, closures, leaves, lending registry, payment records, or attendance."
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {REPORT_CARDS.map((card) => {
            const Icon = card.icon
            return (
              <Link
                key={card.path}
                to={card.path}
                className="group flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900 p-5 transition hover:border-emerald-500/40 hover:bg-slate-800/80"
              >
                <div>
                  <div className={`inline-flex rounded-xl bg-slate-800 p-3 ${card.color}`}>
                    <Icon size={22} />
                  </div>
                  <h2 className="mt-4 text-lg font-semibold text-white group-hover:text-emerald-300">
                    {card.title}
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">
                    {card.description}
                  </p>
                </div>

                <div className="mt-5 flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
                  Open report
                  <ArrowRight size={14} className="transition group-hover:translate-x-0.5" />
                </div>
              </Link>
            )
          })}
        </div>
      </div>
    </AppLayout>
  )
}
