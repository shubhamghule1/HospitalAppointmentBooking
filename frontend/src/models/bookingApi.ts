import type { Booking, PaymentToken, Slot, SlotFilters } from './appointments'

export class ApiError extends Error {
  /** Keep the HTTP status alongside the error message so callers can handle it. */
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

/** Request JSON from the booking API and expose HTTP failures as ApiError. */
async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    // Fall back to the generic message if the error response has no JSON body.
    const problem = await response.json().catch(() => null)
    const detail = typeof problem?.detail === 'string' ? problem.detail : 'Request failed.'
    throw new ApiError(response.status, detail)
  }
  return response.json() as Promise<T>
}

export const bookingApi = {
  /** Fetch available slots using any supplied date and provider filters. */
  listSlots(filters: SlotFilters, signal?: AbortSignal) {
    const query = new URLSearchParams()
    if (filters.date) query.set('date', filters.date)
    if (filters.providerId) query.set('provider_id', filters.providerId)
    const suffix = query.size ? `?${query}` : ''
    return request<Slot[]>(`/slots${suffix}`, { signal })
  },
  /** Request a temporary hold for the selected slot. */
  hold(slotId: string) {
    return request<Booking>(`/slots/${encodeURIComponent(slotId)}/bookings`, { method: 'POST' })
  },
  /** Fetch the current state of a booking, including any active hold deadline. */
  lookup(bookingId: string, signal?: AbortSignal) {
    return request<Booking>(`/bookings/${encodeURIComponent(bookingId)}`, { signal })
  },
  /** Submit a mock payment token and return the resulting booking state. */
  pay(bookingId: string, token: PaymentToken) {
    return request<Booking>(`/bookings/${encodeURIComponent(bookingId)}/payment`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ payment_token: token }),
    })
  },
}
