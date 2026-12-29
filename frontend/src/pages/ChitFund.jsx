import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Edit3,
  Gavel,
  History,
  PlusCircle,
  RefreshCw,
  Users,
  X,
} from 'lucide-react'
import AppLayout from '../components/layout/AppLayout'
import { Modal } from '../components/accounts/Modal'
import ChitGroupsOverview, { ChitStatusBadge } from '../components/chit/ChitGroupsOverview'
import ChitGroupFormModal from '../components/chit/ChitGroupFormModal'
import ChitParticipantsPanel from '../components/chit/ChitParticipantsPanel'
import ChitAuctionsPanel from '../components/chit/ChitAuctionsPanel'
import {
  activateChitGroup,
  completeChitGroup,
  getChitGroupDetail,
  getDailyChitAttendance,
  getPeriodChitAttendance,
  getPeriodPaymentSummary,
  listChitGroups,
  listPeriodChitCollections,
  markChitLeave,
  recordChitPayment,
  removeChitLeave,
} from '../api/chit'
import {
  formatDate,
  formatDateTimeIST,
  formatINR,
  formatINRCompact,
  formatPaymentMethod,
  getErrorMessage,
  getTodayDate,
} from '../utils/reports'

const DRAFT_TABS = [
  { id: 'participants', label: 'Participants', icon: Users },
  { id: 'auctions', label: 'Auctions', icon: Gavel },
]

const ACTIVE_TABS = [
  { id: 'record', label: 'Record Payment', icon: PlusCircle },
  { id: 'daily', label: 'Daily Attendance', icon: CalendarDays },
  { id: 'period', label: 'Period Attendance', icon: ClipboardList },
  { id: 'history', label: 'Transaction History', icon: History },
  { id: 'participants', label: 'Participants', icon: Users },
  { id: 'auctions', label: 'Auctions', icon: Gavel },
]

const COMPLETED_TABS = [
  { id: 'period', label: 'Period Attendance', icon: ClipboardList },
  { id: 'history', label: 'Transaction History', icon: History },
  { id: 'participants', label: 'Participants', icon: Users },
  { id: 'auctions', label: 'Auctions', icon: Gavel },
]

function generateIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

function formatShortDay(isoDate) {
  if (!isoDate) return ''
  const [, month, day] = isoDate.split('-')
  return `${Number(day)}/${Number(month)}`
}

export default function ChitFund() {
  const [groups, setGroups] = useState([])
  const [statusFilter, setStatusFilter] = useState('')
  const [selectedGroupId, setSelectedGroupId] = useState('')
  const [groupDetail, setGroupDetail] = useState(null)
  const [activeTab, setActiveTab] = useState('record')
  const [selectedPeriodNumber, setSelectedPeriodNumber] = useState(null)

  // Group administration modals
  const [groupFormModal, setGroupFormModal] = useState(null) // { mode: 'create' | 'edit', group }
  const [showActivateModal, setShowActivateModal] = useState(false)
  const [showCompleteGroupModal, setShowCompleteGroupModal] = useState(false)
  const [lifecycleSubmitting, setLifecycleSubmitting] = useState(false)
  const [lifecycleError, setLifecycleError] = useState('')

  const [periodSummary, setPeriodSummary] = useState(null)
  const [dailyDate, setDailyDate] = useState(getTodayDate())
  const [dailyAttendance, setDailyAttendance] = useState(null)
  const [periodAttendance, setPeriodAttendance] = useState(null)
  const [historyData, setHistoryData] = useState({ items: [], total: 0 })
  const [historyMethodFilter, setHistoryMethodFilter] = useState('')

  const [loadingGroups, setLoadingGroups] = useState(true)
  const [loadingWorkspace, setLoadingWorkspace] = useState(false)
  const [loadingTab, setLoadingTab] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Record payment form state
  const [accountId, setAccountId] = useState('')
  const [paymentDate, setPaymentDate] = useState(getTodayDate())
  const [amount, setAmount] = useState('')
  const [paymentMethod, setPaymentMethod] = useState('CASH')
  const [notes, setNotes] = useState('')
  const [submittingPayment, setSubmittingPayment] = useState(false)
  const idempotencyKeyRef = useRef(generateIdempotencyKey())
  const workspaceReqIdRef = useRef(0)
  const tabReqIdRef = useRef(0)

  // Leave modal state
  const [leaveTarget, setLeaveTarget] = useState(null)
  const [leaveReason, setLeaveReason] = useState('')
  const [submittingLeave, setSubmittingLeave] = useState(false)

  const activePeriod = useMemo(() => {
    if (!groupDetail?.periods?.length) return null
    return (
      groupDetail.periods.find((p) => p.status === 'ACTIVE') ||
      groupDetail.periods[groupDetail.periods.length - 1]
    )
  }, [groupDetail])

  const loadGroups = useCallback(async (overrideFilter) => {
    const filterValue = overrideFilter !== undefined ? overrideFilter : statusFilter
    setLoadingGroups(true)
    setError('')
    try {
      const data = await listChitGroups(filterValue || undefined)
      setGroups(data)
    } catch (err) {
      setError(getErrorMessage(err, 'Unable to load chit groups right now.'))
    } finally {
      setLoadingGroups(false)
    }
  }, [statusFilter])

  const loadGroupWorkspace = useCallback(async (groupId) => {
    const reqId = ++workspaceReqIdRef.current
    // Invalidate any in-flight tab request belonging to the previous group
    tabReqIdRef.current += 1
    setDailyAttendance(null)
    setPeriodAttendance(null)
    setHistoryData({ items: [], total: 0 })
    setPeriodSummary(null)
    setSelectedPeriodNumber(null)
    setGroupDetail(null)
    setLoadingTab(false)

    if (!groupId) {
      setLoadingWorkspace(false)
      return
    }
    setLoadingWorkspace(true)
    setError('')
    try {
      const detail = await getChitGroupDetail(groupId)
      if (reqId !== workspaceReqIdRef.current) return
      setGroupDetail(detail)

      const allowedTabs =
        detail.status === 'DRAFT'
          ? DRAFT_TABS
          : detail.status === 'COMPLETED'
            ? COMPLETED_TABS
            : ACTIVE_TABS
      setActiveTab((prev) =>
        allowedTabs.some((t) => t.id === prev) ? prev : allowedTabs[0].id
      )

      const periods = detail.periods || []
      const current = periods.find((p) => p.status === 'ACTIVE') || periods[periods.length - 1]
      const nextPeriodNum = current ? current.period_number : null
      setSelectedPeriodNumber(nextPeriodNum)

      const activeParticipants = (detail.participants || []).filter(
        (p) => p.status === 'ACTIVE'
      )
      setAccountId((prev) =>
        prev && activeParticipants.some((p) => p.id === prev)
          ? prev
          : activeParticipants[0]?.id || ''
      )

      if (current) {
        const today = getTodayDate()
        const clampedDate =
          today >= current.start_date && today <= current.end_date
            ? today
            : current.end_date
        setPaymentDate(clampedDate)
        setDailyDate(clampedDate)

        const summary = await getPeriodPaymentSummary(groupId, current.period_number)
        if (reqId !== workspaceReqIdRef.current) return
        setPeriodSummary(summary)
      } else {
        setPeriodSummary(null)
      }
    } catch (err) {
      if (reqId !== workspaceReqIdRef.current) return
      setError(getErrorMessage(err, 'Unable to load chit group details.'))
    } finally {
      if (reqId === workspaceReqIdRef.current) {
        setLoadingWorkspace(false)
      }
    }
  }, [])

  const loadTabData = useCallback(async () => {
    if (!selectedGroupId || !groupDetail || groupDetail.id !== selectedGroupId) return
    if (activeTab === 'record') return

    const reqId = ++tabReqIdRef.current
    setLoadingTab(true)
    try {
      if (activeTab === 'daily') {
        const data = await getDailyChitAttendance(selectedGroupId, dailyDate)
        if (reqId !== tabReqIdRef.current) return
        setDailyAttendance(data)
      } else if (activeTab === 'period' && selectedPeriodNumber) {
        const data = await getPeriodChitAttendance(selectedGroupId, selectedPeriodNumber)
        if (reqId !== tabReqIdRef.current) return
        setPeriodAttendance(data)
      } else if (activeTab === 'history' && selectedPeriodNumber) {
        const params = { limit: 100, offset: 0 }
        if (historyMethodFilter) params.payment_method = historyMethodFilter
        const data = await listPeriodChitCollections(
          selectedGroupId,
          selectedPeriodNumber,
          params
        )
        if (reqId !== tabReqIdRef.current) return
        setHistoryData(data)
      }
    } catch (err) {
      if (reqId !== tabReqIdRef.current) return
      setError(getErrorMessage(err, 'Unable to load chit data for this view.'))
    } finally {
      if (reqId === tabReqIdRef.current) {
        setLoadingTab(false)
      }
    }
  }, [
    activeTab,
    dailyDate,
    groupDetail,
    historyMethodFilter,
    selectedGroupId,
    selectedPeriodNumber,
  ])

  useEffect(() => {
    let cancelled = false
    Promise.resolve().then(() => {
      if (!cancelled) loadGroups()
    })
    return () => {
      cancelled = true
    }
  }, [loadGroups])

  useEffect(() => {
    if (!selectedGroupId) return
    let cancelled = false
    Promise.resolve().then(() => {
      if (!cancelled) loadGroupWorkspace(selectedGroupId)
    })
    return () => {
      cancelled = true
    }
  }, [selectedGroupId, loadGroupWorkspace])

  useEffect(() => {
    let cancelled = false
    Promise.resolve().then(() => {
      if (!cancelled) loadTabData()
    })
    return () => {
      cancelled = true
    }
  }, [loadTabData])

  const handlePaymentSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess('')

    if (!accountId) {
      setError('Please select a chit account.')
      return
    }
    const trimmedAmount = String(amount).trim()
    if (!trimmedAmount || Number(trimmedAmount) <= 0 || Number.isNaN(Number(trimmedAmount))) {
      setError('Please enter a valid positive payment amount.')
      return
    }

    setSubmittingPayment(true)
    try {
      const result = await recordChitPayment({
        chit_account_id: accountId,
        collection_date: paymentDate,
        amount: trimmedAmount,
        payment_method: paymentMethod,
        notes: notes.trim() || null,
        idempotency_key: idempotencyKeyRef.current,
      })

      idempotencyKeyRef.current = generateIdempotencyKey()
      setAmount('')
      setNotes('')
      setSuccess(
        `${formatINR(result.amount)} recorded for ${result.display_name} via ${formatPaymentMethod(
          result.payment_method
        )} on ${formatDate(result.collection_date)}.`
      )

      if (activePeriod) {
        const summary = await getPeriodPaymentSummary(
          selectedGroupId,
          activePeriod.period_number
        )
        setPeriodSummary(summary)
      }
      if (dailyDate) {
        const daily = await getDailyChitAttendance(selectedGroupId, dailyDate)
        setDailyAttendance(daily)
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Could not record payment. Please check the details and try again.'))
    } finally {
      setSubmittingPayment(false)
    }
  }

  const handleConfirmLeave = async () => {
    if (!leaveTarget) return
    setSubmittingLeave(true)
    setError('')
    setSuccess('')
    try {
      await markChitLeave(leaveTarget.chit_account_id, {
        collection_date: dailyDate,
        leave_reason: leaveReason.trim() || null,
      })
      setSuccess(
        `Leave marked for ${leaveTarget.display_name} on ${formatDate(dailyDate)}.`
      )
      setLeaveTarget(null)
      setLeaveReason('')
      const daily = await getDailyChitAttendance(selectedGroupId, dailyDate)
      setDailyAttendance(daily)
    } catch (err) {
      setError(getErrorMessage(err, 'Could not mark leave.'))
    } finally {
      setSubmittingLeave(false)
    }
  }

  const handleRemoveLeave = async (row) => {
    setError('')
    setSuccess('')
    try {
      await removeChitLeave(row.chit_account_id, dailyDate)
      setSuccess(`Leave removed for ${row.display_name} on ${formatDate(dailyDate)}.`)
      const daily = await getDailyChitAttendance(selectedGroupId, dailyDate)
      setDailyAttendance(daily)
    } catch (err) {
      setError(getErrorMessage(err, 'Could not remove leave.'))
    }
  }

  const canRecordInActiveGroup =
    groupDetail?.status === 'ACTIVE' && activePeriod?.status === 'ACTIVE'

  const canCompleteGroup = useMemo(() => {
    if (!groupDetail || groupDetail.status !== 'ACTIVE') return false
    const auctions = groupDetail.auctions || []
    const periods = groupDetail.periods || []
    return (
      auctions.length > 0 &&
      auctions.every((a) => a.status === 'COMPLETED') &&
      periods.every((p) => p.status !== 'ACTIVE')
    )
  }, [groupDetail])

  const visibleTabs = useMemo(() => {
    if (!groupDetail) return []
    if (groupDetail.status === 'DRAFT') return DRAFT_TABS
    if (groupDetail.status === 'COMPLETED') return COMPLETED_TABS
    return ACTIVE_TABS
  }, [groupDetail])

  const handleFeedback = useCallback((type, message) => {
    if (type === 'error') {
      setSuccess('')
      setError(message)
    } else {
      setError('')
      setSuccess(message)
    }
  }, [])

  const handleWorkspaceMutated = useCallback(async () => {
    await Promise.all([
      selectedGroupId ? loadGroupWorkspace(selectedGroupId) : Promise.resolve(),
      loadGroups(),
    ])
  }, [loadGroupWorkspace, loadGroups, selectedGroupId])

  const handleGroupSaved = async (savedGroup) => {
    const wasCreate = groupFormModal?.mode === 'create'
    setGroupFormModal(null)
    handleFeedback(
      'success',
      wasCreate
        ? `Group #${savedGroup.group_code} created successfully.`
        : `Group #${savedGroup.group_code} updated successfully.`
    )
    await loadGroups()
    if (!wasCreate && savedGroup.id === selectedGroupId) {
      await loadGroupWorkspace(savedGroup.id)
    } else {
      setSelectedGroupId(savedGroup.id)
    }
  }

  const handleActivateGroup = async () => {
    if (!groupDetail) return
    setLifecycleError('')
    setLifecycleSubmitting(true)
    try {
      await activateChitGroup(groupDetail.id)
      setShowActivateModal(false)
      handleFeedback(
        'success',
        `Group #${groupDetail.group_code} is now ACTIVE. Membership is permanently locked.`
      )
      await handleWorkspaceMutated()
    } catch (err) {
      setLifecycleError(getErrorMessage(err, 'Could not activate chit group.'))
    } finally {
      setLifecycleSubmitting(false)
    }
  }

  const handleCompleteGroup = async () => {
    if (!groupDetail) return
    setLifecycleError('')
    setLifecycleSubmitting(true)
    try {
      await completeChitGroup(groupDetail.id)
      setShowCompleteGroupModal(false)
      handleFeedback(
        'success',
        `Group #${groupDetail.group_code} has been marked COMPLETED.`
      )
      await handleWorkspaceMutated()
    } catch (err) {
      setLifecycleError(getErrorMessage(err, 'Could not complete chit group.'))
    } finally {
      setLifecycleSubmitting(false)
    }
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Header */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {selectedGroupId && (
              <button
                type="button"
                onClick={() => {
                  workspaceReqIdRef.current += 1
                  tabReqIdRef.current += 1
                  setSelectedGroupId('')
                  setGroupDetail(null)
                  setPeriodSummary(null)
                  setDailyAttendance(null)
                  setPeriodAttendance(null)
                  setHistoryData({ items: [], total: 0 })
                  setSelectedPeriodNumber(null)
                }}
                className="mb-2 inline-flex items-center gap-1.5 text-sm font-medium text-emerald-400 transition hover:text-emerald-300"
              >
                <ArrowLeft size={15} />
                All Groups
              </button>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-bold text-white">
                {groupDetail
                  ? `#${groupDetail.group_code} — ${groupDetail.group_name}`
                  : 'Chit Fund'}
              </h1>
              {groupDetail && <ChitStatusBadge status={groupDetail.status} />}
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {groupDetail
                ? `First auction ${formatDate(groupDetail.first_auction_date)} · ${groupDetail.duration_months} months`
                : 'Manage chit groups, participants, auctions, and period-wise payments separately from loan collections.'}
            </p>
          </div>

          {selectedGroupId && (
            <div className="flex flex-wrap items-center gap-2.5">
              {groupDetail?.status === 'DRAFT' && (
                <>
                  <button
                    type="button"
                    onClick={() => setGroupFormModal({ mode: 'edit', group: groupDetail })}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800"
                  >
                    <Edit3 size={15} />
                    Edit Group
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setLifecycleError('')
                      setShowActivateModal(true)
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
                  >
                    <CheckCircle2 size={15} />
                    Activate Group
                  </button>
                </>
              )}

              {canCompleteGroup && (
                <button
                  type="button"
                  onClick={() => {
                    setLifecycleError('')
                    setShowCompleteGroupModal(true)
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-sky-400"
                >
                  <CheckCircle2 size={15} />
                  Complete Group
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  loadGroups()
                  if (selectedGroupId) loadGroupWorkspace(selectedGroupId)
                }}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
              >
                <RefreshCw size={15} />
                Refresh
              </button>
            </div>
          )}
        </div>

        {/* Feedback Banners */}
        {error && (
          <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            <div className="flex items-start gap-2.5">
              <AlertCircle size={18} className="mt-0.5 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
            <button type="button" onClick={() => setError('')} className="text-rose-300 hover:text-white">
              <X size={16} />
            </button>
          </div>
        )}

        {success && (
          <div className="flex items-start justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
            <div className="flex items-start gap-2.5">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-400" />
              <span>{success}</span>
            </div>
            <button type="button" onClick={() => setSuccess('')} className="text-emerald-300 hover:text-white">
              <X size={16} />
            </button>
          </div>
        )}

        {/* Default Landing View: Group Overview */}
        {!selectedGroupId ? (
          <ChitGroupsOverview
            groups={groups}
            statusFilter={statusFilter}
            onStatusFilterChange={(next) => {
              setStatusFilter(next)
            }}
            loading={loadingGroups}
            onRefresh={() => loadGroups()}
            onCreateGroup={() => setGroupFormModal({ mode: 'create', group: null })}
            onSelectGroup={(id) => setSelectedGroupId(id)}
          />
        ) : loadingWorkspace ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
            Loading chit group workspace...
          </div>
        ) : !groupDetail ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-10 text-center">
            <p className="text-base font-medium text-white">Chit group could not be loaded</p>
            <button
              type="button"
              onClick={() => setSelectedGroupId('')}
              className="mt-3 rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800"
            >
              Back to All Groups
            </button>
          </div>
        ) : (
          <>
            {/* Group Overview Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs uppercase tracking-wider text-slate-400">Group</p>
                <p className="mt-1 text-lg font-bold text-white">
                  #{groupDetail.group_code}
                </p>
                <p className="mt-0.5 truncate text-sm text-slate-400">
                  {groupDetail.group_name}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs uppercase tracking-wider text-slate-400">Current Period</p>
                <p className="mt-1 text-lg font-bold text-white">
                  {activePeriod ? `Period ${activePeriod.period_number}` : 'Not Started'}
                </p>
                <p className="mt-0.5 text-xs text-slate-400">
                  {activePeriod
                    ? `${formatDate(activePeriod.start_date)} – ${formatDate(activePeriod.end_date)}`
                    : 'Activate group to open Period 1'}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs uppercase tracking-wider text-slate-400">Tracked Participants</p>
                <p className="mt-1 text-lg font-bold text-white">
                  {groupDetail.participants?.length || 0}
                </p>
                <p className="mt-0.5 text-xs text-slate-400">
                  Status: {groupDetail.status}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs uppercase tracking-wider text-slate-400">
                  Collected This Period
                </p>
                <p className="mt-1 text-lg font-bold text-emerald-400">
                  {formatINR(periodSummary?.total_collected || 0)}
                </p>
                <p className="mt-0.5 text-xs text-slate-400">
                  Cash {formatINRCompact(periodSummary?.cash_total || 0) || '₹0'} · GPay{' '}
                  {formatINRCompact(periodSummary?.upi_total || 0) || '₹0'}
                </p>
              </div>
            </div>

            {/* Tabs */}
            <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
              {visibleTabs.map((tab) => {
                const Icon = tab.icon
                const active = activeTab === tab.id
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition ${
                      active
                        ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-white'
                    }`}
                  >
                    <Icon size={16} />
                    {tab.label}
                  </button>
                )
              })}
            </div>

            {/* TAB 1: RECORD PAYMENT */}
            {activeTab === 'record' && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                <h2 className="text-lg font-semibold text-white">Record Chit Payment</h2>
                <p className="mt-1 text-sm text-slate-400">
                  Any positive amount is accepted. Multiple payments on the same date are allowed.
                </p>

                {!canRecordInActiveGroup ? (
                  <div className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
                    Payments can only be recorded when the chit group and a payment period are active.
                  </div>
                ) : (
                  <form onSubmit={handlePaymentSubmit} className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Chit Account
                      </label>
                      <select
                        value={accountId}
                        onChange={(e) => {
                          setAccountId(e.target.value)
                          idempotencyKeyRef.current = generateIdempotencyKey()
                        }}
                        required
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                      >
                        <option value="">Select account</option>
                        {(groupDetail.participants || [])
                          .filter((p) => p.status === 'ACTIVE')
                          .map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.display_name} ({p.mobile_number})
                            </option>
                          ))}
                      </select>
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Payment Date
                      </label>
                      <input
                        type="date"
                        value={paymentDate}
                        min={activePeriod.start_date}
                        max={activePeriod.end_date}
                        onChange={(e) => {
                          setPaymentDate(e.target.value)
                          idempotencyKeyRef.current = generateIdempotencyKey()
                        }}
                        required
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Amount (₹)
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        placeholder="Enter amount"
                        value={amount}
                        onChange={(e) => {
                          setAmount(e.target.value)
                          idempotencyKeyRef.current = generateIdempotencyKey()
                        }}
                        required
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Payment Method
                      </label>
                      <div className="grid grid-cols-2 gap-2">
                        {[
                          { value: 'CASH', label: 'Cash' },
                          { value: 'UPI', label: 'GPay' },
                        ].map((opt) => (
                          <button
                            key={opt.value}
                            type="button"
                            onClick={() => {
                              setPaymentMethod(opt.value)
                              idempotencyKeyRef.current = generateIdempotencyKey()
                            }}
                            className={`rounded-xl border px-4 py-2.5 text-sm font-medium transition ${
                              paymentMethod === opt.value
                                ? 'border-emerald-500 bg-emerald-500/20 text-emerald-300'
                                : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-600'
                            }`}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="md:col-span-2">
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Notes (Optional)
                      </label>
                      <input
                        type="text"
                        maxLength={1000}
                        placeholder="Optional note for this payment"
                        value={notes}
                        onChange={(e) => {
                          setNotes(e.target.value)
                          idempotencyKeyRef.current = generateIdempotencyKey()
                        }}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                      />
                    </div>

                    <div className="md:col-span-2 flex justify-end">
                      <button
                        type="submit"
                        disabled={submittingPayment}
                        className="rounded-xl bg-emerald-500 px-6 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {submittingPayment ? 'Recording...' : 'Record Payment'}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}

            {/* TAB 2: DAILY ATTENDANCE */}
            {activeTab === 'daily' && (
              <div className="space-y-4">
                <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-3">
                    <label className="text-sm font-medium text-slate-300">Date</label>
                    <input
                      type="date"
                      value={dailyDate}
                      onChange={(e) => setDailyDate(e.target.value)}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    />
                  </div>
                  {dailyAttendance && (
                    <div className="text-sm text-slate-300">
                      Total:{' '}
                      <span className="font-semibold text-emerald-400">
                        {formatINR(dailyAttendance.total_collected)}
                      </span>{' '}
                      · Cash {formatINR(dailyAttendance.cash_total)} · GPay{' '}
                      {formatINR(dailyAttendance.upi_total)}
                    </div>
                  )}
                </div>

                <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="px-4 py-3">Customer</th>
                        <th className="px-4 py-3 text-right">Payment Amount</th>
                        <th className="px-4 py-3 text-right">Cash</th>
                        <th className="px-4 py-3 text-right">GPay</th>
                        <th className="px-4 py-3 text-center">Count</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Leave</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {loadingTab ? (
                        <tr>
                          <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                            Loading daily attendance...
                          </td>
                        </tr>
                      ) : !dailyAttendance?.items?.length ? (
                        <tr>
                          <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                            No tracked participants in this group.
                          </td>
                        </tr>
                      ) : (
                        dailyAttendance.items.map((row) => (
                          <tr key={row.chit_account_id} className="hover:bg-slate-800/30">
                            <td className="px-4 py-3 font-medium text-white">
                              {row.display_name}
                            </td>
                            <td className="px-4 py-3 text-right font-medium text-emerald-400">
                              {row.status === 'PAID' ? formatINR(row.total_paid) : '-'}
                            </td>
                            <td className="px-4 py-3 text-right text-slate-300">
                              {row.cash_amount > 0 ? formatINR(row.cash_amount) : '-'}
                            </td>
                            <td className="px-4 py-3 text-right text-slate-300">
                              {row.upi_amount > 0 ? formatINR(row.upi_amount) : '-'}
                            </td>
                            <td className="px-4 py-3 text-center text-slate-300">
                              {row.transaction_count}
                            </td>
                            <td className="px-4 py-3">
                              {row.status === 'PAID' && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                                  Paid
                                  {row.has_conflict && (
                                    <span title="Conflict: both payment and leave exist for this date">
                                      (Conflict)
                                    </span>
                                  )}
                                </span>
                              )}
                              {row.status === 'LEAVE' && (
                                <span
                                  title={row.leave_reason || 'Leave marked'}
                                  className="inline-flex rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-300"
                                >
                                  Leave
                                </span>
                              )}
                              {row.status === 'NO_PAYMENT' && (
                                <span className="inline-flex rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-400">
                                  No Payment
                                </span>
                              )}
                            </td>
                            <td className="px-4 py-3 text-right">
                              {row.status === 'NO_PAYMENT' && canRecordInActiveGroup && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setLeaveTarget(row)
                                    setLeaveReason('')
                                  }}
                                  className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-xs font-medium text-amber-300 hover:bg-amber-500/20"
                                >
                                  Mark Leave
                                </button>
                              )}
                              {row.status === 'LEAVE' && canRecordInActiveGroup && (
                                <button
                                  type="button"
                                  onClick={() => handleRemoveLeave(row)}
                                  className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300 hover:bg-slate-700"
                                >
                                  Remove Leave
                                </button>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* TAB 3: PERIOD ATTENDANCE */}
            {activeTab === 'period' && (
              <div className="space-y-4">
                <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-3">
                    <label className="text-sm font-medium text-slate-300">Period</label>
                    <select
                      value={selectedPeriodNumber || ''}
                      onChange={(e) => setSelectedPeriodNumber(Number(e.target.value))}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    >
                      {(groupDetail.periods || []).map((p) => (
                        <option key={p.id} value={p.period_number}>
                          Period {p.period_number} ({formatDate(p.start_date)} – {formatDate(p.end_date)})
                        </option>
                      ))}
                    </select>
                  </div>
                  <p className="text-xs text-slate-400">
                    Scroll horizontally to view all period dates · Amber <span className="text-amber-300">-</span> = Leave
                  </p>
                </div>

                <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
                  {loadingTab ? (
                    <div className="px-4 py-8 text-center text-sm text-slate-400">
                      Loading period attendance...
                    </div>
                  ) : !periodAttendance?.items?.length ? (
                    <div className="px-4 py-8 text-center text-sm text-slate-400">
                      No period attendance data available.
                    </div>
                  ) : (
                    <table className="min-w-max border-collapse text-xs">
                      <thead className="bg-slate-950 text-slate-400">
                        <tr>
                          <th className="sticky left-0 z-10 border-b border-r border-slate-800 bg-slate-950 px-3 py-2.5 text-left font-semibold">
                            Customer
                          </th>
                          {periodAttendance.dates.map((d) => (
                            <th
                              key={d}
                              className="border-b border-r border-slate-800/70 px-2 py-2.5 text-center font-medium"
                            >
                              {formatShortDay(d)}
                            </th>
                          ))}
                          <th className="border-b border-slate-800 px-3 py-2.5 text-right font-semibold text-emerald-300">
                            Period Total
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {periodAttendance.items.map((row) => (
                          <tr key={row.chit_account_id} className="hover:bg-slate-800/30">
                            <td className="sticky left-0 z-10 border-r border-slate-800 bg-slate-900 px-3 py-2.5 font-medium text-white">
                              {row.display_name}
                            </td>
                            {row.days.map((cell) => (
                              <td
                                key={cell.date}
                                title={
                                  cell.status === 'PAID'
                                    ? `${formatINR(cell.total_paid)} (${cell.transaction_count} tx)`
                                    : cell.status === 'LEAVE'
                                    ? `Leave${cell.leave_reason ? `: ${cell.leave_reason}` : ''}`
                                    : 'No payment'
                                }
                                className={`border-r border-slate-800/50 px-2 py-2.5 text-center ${
                                  cell.status === 'PAID'
                                    ? 'font-medium text-emerald-400'
                                    : cell.status === 'LEAVE'
                                    ? 'bg-amber-500/10 font-semibold text-amber-300'
                                    : 'text-slate-600'
                                }`}
                              >
                                {cell.status === 'PAID'
                                  ? formatINRCompact(cell.total_paid)
                                  : '-'}
                              </td>
                            ))}
                            <td className="px-3 py-2.5 text-right font-semibold text-emerald-300">
                              {formatINR(row.period_total)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                      <tfoot className="border-t border-slate-700 bg-slate-950/70">
                        <tr>
                          <td
                            colSpan={periodAttendance.dates.length + 1}
                            className="px-3 py-2.5 text-right font-semibold text-slate-300"
                          >
                            Group Period Total
                          </td>
                          <td className="px-3 py-2.5 text-right font-bold text-emerald-400">
                            {formatINR(periodAttendance.total_collected)}
                          </td>
                        </tr>
                      </tfoot>
                    </table>
                  )}
                </div>
              </div>
            )}

            {/* TAB 4: TRANSACTION HISTORY */}
            {activeTab === 'history' && (
              <div className="space-y-4">
                <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-3">
                    <select
                      value={selectedPeriodNumber || ''}
                      onChange={(e) => setSelectedPeriodNumber(Number(e.target.value))}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    >
                      {(groupDetail.periods || []).map((p) => (
                        <option key={p.id} value={p.period_number}>
                          Period {p.period_number}
                        </option>
                      ))}
                    </select>

                    <select
                      value={historyMethodFilter}
                      onChange={(e) => setHistoryMethodFilter(e.target.value)}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    >
                      <option value="">All Methods</option>
                      <option value="CASH">Cash</option>
                      <option value="UPI">GPay</option>
                    </select>
                  </div>
                  <p className="text-xs text-slate-400">
                    {historyData.total} transaction{historyData.total === 1 ? '' : 's'}
                  </p>
                </div>

                <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Customer</th>
                        <th className="px-4 py-3 text-right">Amount</th>
                        <th className="px-4 py-3">Method</th>
                        <th className="px-4 py-3">Notes</th>
                        <th className="px-4 py-3">Recorded At</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {loadingTab ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                            Loading transactions...
                          </td>
                        </tr>
                      ) : !historyData.items.length ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                            No chit payments recorded for this period yet.
                          </td>
                        </tr>
                      ) : (
                        historyData.items.map((tx) => (
                          <tr key={tx.id} className="hover:bg-slate-800/30">
                            <td className="px-4 py-3 text-slate-300">
                              {formatDate(tx.collection_date)}
                            </td>
                            <td className="px-4 py-3 font-medium text-white">
                              {tx.display_name}
                            </td>
                            <td className="px-4 py-3 text-right font-semibold text-emerald-400">
                              {formatINR(tx.amount)}
                            </td>
                            <td className="px-4 py-3 text-slate-300">
                              {formatPaymentMethod(tx.payment_method)}
                            </td>
                            <td className="px-4 py-3 text-slate-400">
                              {tx.notes || '—'}
                            </td>
                            <td className="px-4 py-3 text-xs text-slate-400">
                              {formatDateTimeIST(tx.collected_at)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* TAB 5: PARTICIPANTS */}
            {activeTab === 'participants' && (
              <ChitParticipantsPanel
                groupDetail={groupDetail}
                onMutated={handleWorkspaceMutated}
                onFeedback={handleFeedback}
              />
            )}

            {/* TAB 6: AUCTIONS */}
            {activeTab === 'auctions' && (
              <ChitAuctionsPanel
                groupDetail={groupDetail}
                onMutated={handleWorkspaceMutated}
                onFeedback={handleFeedback}
              />
            )}
          </>
        )}

        {/* Group Create / Edit Modal */}
        {groupFormModal && (
          <ChitGroupFormModal
            mode={groupFormModal.mode}
            group={groupFormModal.group}
            onClose={() => setGroupFormModal(null)}
            onSaved={handleGroupSaved}
          />
        )}

        {/* Activate Group Confirmation Modal */}
        {showActivateModal && groupDetail && (
          <Modal
            title={`Activate #${groupDetail.group_code}?`}
            subtitle={groupDetail.group_name}
            onClose={() => setShowActivateModal(false)}
          >
            <div className="space-y-4">
              {lifecycleError && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                  {lifecycleError}
                </div>
              )}
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
                Activating this group permanently locks its membership. You will not be able to add or remove participants after activation.
              </div>
              <p className="text-sm text-slate-300">
                Cycle 0 (initial auction) will be marked completed and Period 1 will open immediately.
              </p>
              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowActivateModal(false)}
                  className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={lifecycleSubmitting}
                  onClick={handleActivateGroup}
                  className="rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
                >
                  {lifecycleSubmitting ? 'Activating...' : 'Confirm Activation'}
                </button>
              </div>
            </div>
          </Modal>
        )}

        {/* Complete Group Confirmation Modal */}
        {showCompleteGroupModal && groupDetail && (
          <Modal
            title={`Complete #${groupDetail.group_code}?`}
            subtitle={groupDetail.group_name}
            onClose={() => setShowCompleteGroupModal(false)}
          >
            <div className="space-y-4">
              {lifecycleError && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                  {lifecycleError}
                </div>
              )}
              <p className="text-sm text-slate-300">
                Marking this group COMPLETED makes it permanently read-only for payments, leave, membership, and auction changes. Historical records remain accessible.
              </p>
              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCompleteGroupModal(false)}
                  className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={lifecycleSubmitting}
                  onClick={handleCompleteGroup}
                  className="rounded-xl bg-sky-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-60"
                >
                  {lifecycleSubmitting ? 'Completing...' : 'Confirm Completion'}
                </button>
              </div>
            </div>
          </Modal>
        )}

        {/* Mark Leave Modal */}
        {leaveTarget && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4">
            <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
              <h3 className="text-lg font-semibold text-white">Mark Chit Leave</h3>
              <p className="mt-1 text-sm text-slate-400">
                Mark explicit leave for{' '}
                <span className="font-medium text-white">{leaveTarget.display_name}</span> on{' '}
                <span className="font-medium text-white">{formatDate(dailyDate)}</span>.
              </p>

              <div className="mt-4">
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Reason (Optional)
                </label>
                <input
                  type="text"
                  maxLength={500}
                  placeholder="Optional leave reason"
                  value={leaveReason}
                  onChange={(e) => setLeaveReason(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div className="mt-6 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setLeaveTarget(null)}
                  className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={submittingLeave}
                  onClick={handleConfirmLeave}
                  className="rounded-xl bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-60"
                >
                  {submittingLeave ? 'Saving...' : 'Confirm Leave'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppLayout>
  )
}
