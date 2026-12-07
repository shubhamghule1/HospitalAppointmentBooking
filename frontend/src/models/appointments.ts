export interface Slot {
  id: string
  provider_id: string
  starts_at: string
  ends_at: string
}

export interface SlotFilters {
  date: string
  providerId: string
}

interface BookingIdentity {
  booking_id: string
  slot_id: string
}

export type Booking =
  | (BookingIdentity & { status: 'HELD'; hold_expires_at: string })
  | (BookingIdentity & {
      status: 'CONFIRMED' | 'CANCELLED' | 'EXPIRED'
      hold_expires_at: null
    })

export type PaymentToken = 'mock-success' | 'mock-failure'

const clinicZone = 'Asia/Kolkata'
const dayLabel = new Intl.DateTimeFormat('en-IN', {
  timeZone: clinicZone,
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})
const timeLabel = new Intl.DateTimeFormat('en-IN', {
  timeZone: clinicZone,
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
})
const dayKey = new Intl.DateTimeFormat('en-CA', {
  timeZone: clinicZone,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/** Format a date as the clinic-local day key used for grouping. */
export const clinicDate = (date: Date) => dayKey.format(date)
/** Format a timestamp as a clinic-local day heading. */
export const appointmentDay = (timestamp: string) => dayLabel.format(new Date(timestamp))
/** Format a timestamp as a clinic-local time with AM or PM. */
export const appointmentTime = (timestamp: string) => timeLabel.format(new Date(timestamp))
/** Turn demo provider IDs into labels and preserve other provider IDs. */
export const providerName = (id: string) => {
  const demoProvider = /^provider-(\d+)$/.exec(id)
  return demoProvider ? `Provider ${demoProvider[1]}` : id
}

/** Group slots by clinic-local date while preserving their input order. */
export function groupSlots(slots: Slot[]) {
  const days = new Map<string, Slot[]>()
  for (const slot of slots) {
    const day = clinicDate(new Date(slot.starts_at))
    const group = days.get(day)
    if (group) group.push(slot)
    else days.set(day, [slot])
  }
  return [...days.entries()]
}
