import type { Booking, PaymentToken, Slot, SlotFilters } from './appointments'

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    const detail = typeof problem?.detail === 'string' ? problem.detail : 'Request failed.'
    throw new ApiError(response.status, detail)
  }
  return response.json() as Promise<T>
}

export const bookingApi = {
  listSlots(filters: SlotFilters, signal?: AbortSignal) {
    const query = new URLSearchParams()
    if (filters.date) query.set('date', filters.date)
    if (filters.providerId) query.set('provider_id', filters.providerId)
    const suffix = query.size ? `?${query}` : ''
    return request<Slot[]>(`/slots${suffix}`, { signal })
  },
  hold(slotId: string) {
    return request<Booking>(`/slots/${encodeURIComponent(slotId)}/bookings`, { method: 'POST' })
  },
  lookup(bookingId: string, signal?: AbortSignal) {
    return request<Booking>(`/bookings/${encodeURIComponent(bookingId)}`, { signal })
  },
  pay(bookingId: string, token: PaymentToken) {
    return request<Booking>(`/bookings/${encodeURIComponent(bookingId)}/payment`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ payment_token: token }),
    })
  },
}
