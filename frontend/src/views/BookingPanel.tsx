import type { Ref } from 'react'
import type { useAppointments } from '../controllers/useAppointments'
import { appointmentDay, appointmentTime, providerName } from '../models/appointments'

type Controller = ReturnType<typeof useAppointments>

const outcomes = {
  CONFIRMED: ['Appointment confirmed', 'Keep your booking reference for your records.'],
  CANCELLED: ['Payment failed', 'The time slot is available to book again.'],
  EXPIRED: ['Hold expired', 'You can select an available appointment and try again.'],
} as const

/** Format the remaining hold time as minutes and zero-padded seconds. */
function countdown(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** Show the selected appointment, the available booking actions, and their results. */
export function BookingPanel({ controller, headingRef }: { controller: Controller; headingRef: Ref<HTMLHeadingElement> }) {
  const { selected, booking, recovering, recoveryError, action, actionError, secondsLeft } = controller

  return (
    <aside className="surface booking-panel" aria-labelledby="booking-title">
      <h2 id="booking-title" ref={headingRef} tabIndex={-1}>Your booking</h2>
      {selected && (
        <dl className="appointment-summary">
          <div><dt>Provider</dt><dd>{providerName(selected.provider_id)}</dd></div>
          <div><dt>Date</dt><dd>{appointmentDay(selected.starts_at)}</dd></div>
          <div><dt>Time</dt><dd>{appointmentTime(selected.starts_at)} – {appointmentTime(selected.ends_at)}</dd></div>
        </dl>
      )}
      {actionError && <p className="notice error" role="alert">{actionError}</p>}
      {recovering ? <p role="status">Checking booking status…</p>
        : recoveryError ? (
          <>
            <p className="notice error" role="alert">{recoveryError}</p>
            <button className="secondary" onClick={controller.checkBooking}>Check booking status</button>
          </>
        ) : booking?.status === 'HELD' ? (
          <>
            <div className="hold-banner">
              <span>{secondsLeft ? 'Time left to confirm' : 'Checking hold status'}</span>
              <strong role="timer" aria-label="Time remaining">{countdown(secondsLeft)}</strong>
            </div>
            <div className="booking-actions">
              {/* The two actions exercise the success and failure paths without a real charge. */}
              <button className="primary" disabled={Boolean(action) || !secondsLeft} onClick={() => void controller.pay('mock-success')}>
                {action === 'pay' ? 'Processing payment…' : 'Confirm with mock payment'}
              </button>
              <button className="secondary" disabled={Boolean(action) || !secondsLeft} onClick={() => void controller.pay('mock-failure')}>
                Simulate payment failure
              </button>
              {(actionError || !secondsLeft) && (
                <button className="text-button" disabled={Boolean(action)} onClick={controller.checkBooking}>Check booking status</button>
              )}
            </div>
          </>
        ) : booking ? (
          <>
            <div className={`notice ${booking.status === 'CONFIRMED' ? 'success' : 'neutral'}`} role="status">
              <strong>{outcomes[booking.status][0]}</strong>
              <p>{outcomes[booking.status][1]}</p>
            </div>
            {booking.status === 'CONFIRMED' && (
              <p className="reference"><span>Booking reference</span><code>{booking.booking_id}</code></p>
            )}
            <button className="secondary" onClick={controller.startOver}>Find another appointment</button>
          </>
        ) : selected ? (
          // Claim the selected slot before offering either payment action.
          <button className="primary" disabled={Boolean(action)} onClick={() => void controller.holdSelected()}>
            {action === 'hold' ? 'Holding appointment…' : 'Hold appointment'}
          </button>
        ) : (
          <div className="booking-placeholder">
            <p>Select an available time to review your appointment here.</p>
          </div>
        )}
    </aside>
  )
}
