import { useRef } from 'react'
import { useAppointments } from '../controllers/useAppointments'
import {
  appointmentDay, appointmentTime, groupSlots, providerName,
  type Slot, type SlotFilters,
} from '../models/appointments'
import { BookingPanel } from './BookingPanel'

/** Render provider and date filters, including an action to clear both. */
function Filters({
  filters, providers, onChange,
}: { filters: SlotFilters; providers: string[]; onChange: (next: SlotFilters) => void }) {
  return (
    <div className="filters">
      {/* Each filter updates one field so the other selection stays in effect. */}
      <label>
        Provider
        <select value={filters.providerId} onChange={(event) => onChange({ ...filters, providerId: event.target.value })}>
          <option value="">All providers</option>
          {providers.map((id) => <option key={id} value={id}>{providerName(id)}</option>)}
        </select>
      </label>
      <label>
        Date
        <input type="date" value={filters.date} onChange={(event) => onChange({ ...filters, date: event.target.value })} />
      </label>
      {(filters.date || filters.providerId) && (
        <button className="text-button" onClick={() => onChange({ date: '', providerId: '' })}>Clear filters</button>
      )}
    </div>
  )
}

/** Display selectable appointments grouped by clinic date. */
function SlotList({
  slots, selected, disabled, onSelect,
}: { slots: Slot[]; selected: Slot | null; disabled: boolean; onSelect: (slot: Slot) => void }) {
  // Render one section per clinic day and one selection button per slot.
  return groupSlots(slots).map(([day, items]) => (
    <section className="day" key={day}>
      <h3>{appointmentDay(items[0].starts_at)}</h3>
      <div className="slot-grid">
        {items.map((slot) => (
          <button
            className="slot"
            key={slot.id}
            disabled={disabled}
            aria-pressed={selected?.id === slot.id}
            onClick={() => onSelect(slot)}
          >
            <span className="slot-time">{appointmentTime(slot.starts_at)}</span>
            <span className="slot-provider">{providerName(slot.provider_id)}</span>
          </button>
        ))}
      </div>
    </section>
  ))
}

/** Combine appointment availability with the panel for reviewing and confirming a booking. */
export function AppointmentPage() {
  const controller = useAppointments()
  const bookingHeading = useRef<HTMLHeadingElement>(null)

  /** Select the slot and move focus to the booking panel on narrow screens. */
  function selectSlot(slot: Slot) {
    controller.selectSlot(slot)
    if (window.matchMedia('(max-width: 760px)').matches) {
      bookingHeading.current?.focus()
    }
  }

  const blocked = Boolean(
    controller.action || controller.recovering || controller.recoveryError ||
    controller.booking?.status === 'HELD',
  )

  return (
    <>
      <header className="site-header">
        <div className="shell header-inner">
          <span className="brand"><span className="brand-mark" aria-hidden="true">+</span> Appointment desk</span>
          <span className="timezone">Clinic time · IST</span>
        </div>
      </header>
      <main className="shell">
        <div className="intro">
          <h1>Book an appointment</h1>
          <p>Choose an available time, then review and confirm your appointment.</p>
        </div>
        <div className="workspace">
          <section className="surface availability" aria-labelledby="availability-title">
            <div className="section-heading">
              <h2 id="availability-title">Available appointments</h2>
              {!controller.loading && !controller.listError && (
                <span className="result-count" role="status">{controller.slots.length} available</span>
              )}
            </div>
            <Filters filters={controller.filters} providers={controller.providers} onChange={controller.changeFilters} />
            <div className="results" aria-busy={controller.loading}>
              {controller.loading ? <p role="status">Loading appointments…</p>
                : controller.listError ? (
                  <div className="empty">
                    <p role="alert">{controller.listError}</p>
                    <button className="secondary" onClick={controller.refresh}>Retry</button>
                  </div>
                ) : controller.slots.length === 0 ? (
                  <p className="empty">No appointments match these filters.</p>
                ) : (
                  <SlotList slots={controller.slots} selected={controller.selected} disabled={blocked} onSelect={selectSlot} />
                )}
            </div>
          </section>
          <BookingPanel controller={controller} headingRef={bookingHeading} />
        </div>
      </main>
    </>
  )
}
