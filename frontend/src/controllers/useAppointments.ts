import { useEffect, useRef, useState } from 'react'
import type { Booking, PaymentToken, Slot, SlotFilters } from '../models/appointments'
import { ApiError, bookingApi } from '../models/bookingApi'

const initialFilters: SlotFilters = { date: '', providerId: '' }
const storageKey = 'appointment-booking-id'

/** Read the last booking ID saved for this browser tab. */
function storedBookingId() {
  try {
    return sessionStorage.getItem(storageKey)
  } catch {
    return null
  }
}

/** Save or clear the booking ID used to recover a booking after reload. */
function rememberBooking(id: string | null) {
  try {
    if (id) sessionStorage.setItem(storageKey, id)
    else sessionStorage.removeItem(storageKey)
  } catch {
    // The booking remains usable when the browser blocks session storage.
  }
}

/** Prefer the API message for client errors and use the fallback otherwise. */
function errorMessage(error: unknown, fallback: string) {
  return error instanceof ApiError && error.status < 500 ? error.message : fallback
}

/** Manage slot browsing, hold recovery, the countdown, and payment actions. */
export function useAppointments() {
  const [filters, setFilters] = useState(initialFilters)
  const [slots, setSlots] = useState<Slot[]>([])
  const [providers, setProviders] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState<Slot | null>(null)
  const [booking, setBooking] = useState<Booking | null>(null)
  // Show recovery as pending on the first render when this tab has a booking ID.
  const [recoveryId, setRecoveryId] = useState(storedBookingId)
  const [recovering, setRecovering] = useState(() => Boolean(storedBookingId()))
  const [recoveryError, setRecoveryError] = useState('')
  const [recoveryRevision, setRecoveryRevision] = useState(0)
  const [actionError, setActionError] = useState('')
  const [action, setAction] = useState<'hold' | 'pay' | null>(null)
  const busy = useRef(false)
  const [now, setNow] = useState(Date.now)

  /** Trigger a new availability request using the current filters. */
  function refresh() {
    setLoading(true)
    setRevision((current) => current + 1)
  }

  // Reload slots after a filter change or refresh, and cancel stale requests.
  useEffect(() => {
    const abort = new AbortController()
    bookingApi.listSlots(filters, abort.signal).then((items) => {
      if (abort.signal.aborted) return
      setSlots(items)
      // Preserve known provider choices even when the current filter hides them.
      setProviders((current) => [...new Set([...current, ...items.map((item) => item.provider_id)])].sort())
      setListError('')
    }).catch(() => {
      if (!abort.signal.aborted) setListError('Could not load appointments. Please try again.')
    }).finally(() => {
      if (!abort.signal.aborted) setLoading(false)
    })
    return () => abort.abort()
  }, [filters, revision])

  // Recover the saved booking and clear its saved ID if the API can no longer find it.
  useEffect(() => {
    if (!recoveryId) return
    const abort = new AbortController()
    bookingApi.lookup(recoveryId, abort.signal).then((result) => {
      if (abort.signal.aborted) return
      setNow(Date.now())
      setBooking(result)
      setRecoveryError('')
    }).catch((error: unknown) => {
      if (abort.signal.aborted) return
      if (error instanceof ApiError && error.status === 404) {
        rememberBooking(null)
        setRecoveryId(null)
      } else {
        setRecoveryError('Could not recover your booking. Try again to check its current status.')
      }
    }).finally(() => {
      if (!abort.signal.aborted) setRecovering(false)
    })
    return () => abort.abort()
  }, [recoveryId, recoveryRevision])

  const deadline = booking?.status === 'HELD' ? Date.parse(booking.hold_expires_at) : null
  const secondsLeft = deadline === null ? 0 : Math.max(0, Math.ceil((deadline - now) / 1000))

  // Run the countdown timer only while a hold has a deadline.
  useEffect(() => {
    if (deadline === null) return
    const timer = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(timer)
  }, [deadline])

  // Verify a hold with the API when the browser countdown reaches zero.
  useEffect(() => {
    if (!booking || booking.status !== 'HELD' || secondsLeft !== 0 || action || recovering) return
    const id = booking.booking_id
    const abort = new AbortController()
    let retry: number | undefined

    /** Check the hold with the server and retry while it remains active. */
    function checkExpiry() {
      // The backend decides expiry. A skewed client clock can reach zero first.
      bookingApi.lookup(id, abort.signal).then((result) => {
        if (abort.signal.aborted) return
        if (result.status === 'HELD') {
          retry = window.setTimeout(checkExpiry, 1000)
        } else {
          setBooking(result)
          setActionError('')
          refresh()
        }
      }).catch(() => {
        if (!abort.signal.aborted) setActionError('Could not check the booking status. Check again below.')
      })
    }

    checkExpiry()
    return () => {
      abort.abort()
      window.clearTimeout(retry)
    }
  }, [booking, secondsLeft, action, recovering])

  /** Apply the new filters and show loading while results are fetched. */
  function changeFilters(next: SlotFilters) {
    setLoading(true)
    setFilters(next)
  }

  /** Select a slot and clear the previous booking when no hold is active. */
  function selectSlot(slot: Slot) {
    if (busy.current || recovering || recoveryError || booking?.status === 'HELD') return
    setSelected(slot)
    setBooking(null)
    setRecoveryId(null)
    rememberBooking(null)
    setActionError('')
  }

  /** Hold the selected slot and save its booking ID for recovery. */
  async function holdSelected() {
    if (!selected || busy.current || booking || recovering || recoveryError) return
    busy.current = true
    setAction('hold')
    setActionError('')
    try {
      const result = await bookingApi.hold(selected.id)
      rememberBooking(result.booking_id)
      setNow(Date.now())
      setBooking(result)
      refresh()
    } catch (error) {
      setActionError(errorMessage(error, 'Could not hold this appointment. Please try again.'))
      if (error instanceof ApiError && (error.status === 409 || error.status === 404)) {
        setSelected(null)
        refresh()
      }
    } finally {
      busy.current = false
      setAction(null)
    }
  }

  /** Submit payment for an active hold and reconcile the result with availability. */
  async function pay(token: PaymentToken) {
    if (booking?.status !== 'HELD' || busy.current || Date.parse(booking.hold_expires_at) <= Date.now()) return
    busy.current = true
    setAction('pay')
    setActionError('')
    try {
      setBooking(await bookingApi.pay(booking.booking_id, token))
      refresh()
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setBooking({ ...booking, status: 'EXPIRED', hold_expires_at: null })
        refresh()
      } else {
        setActionError(errorMessage(error, 'Payment status could not be verified. Check the booking or retry.'))
      }
    } finally {
      busy.current = false
      setAction(null)
    }
  }

  /** Retry the current booking lookup and refresh available slots. */
  function checkBooking() {
    const id = booking?.booking_id ?? recoveryId
    if (!id || busy.current) return
    setRecovering(true)
    setRecoveryError('')
    setActionError('')
    setRecoveryId(id)
    setRecoveryRevision((current) => current + 1)
    refresh()
  }

  /** Clear a finished booking so the patient can select another appointment. */
  function startOver() {
    if (busy.current || booking?.status === 'HELD') return
    rememberBooking(null)
    setRecoveryId(null)
    setSelected(null)
    setBooking(null)
    setActionError('')
    refresh()
  }

  return {
    filters, slots, providers, loading, listError, selected, booking,
    recovering, recoveryError, actionError, action, secondsLeft,
    changeFilters, selectSlot, holdSelected, pay, checkBooking, startOver, refresh,
  }
}
