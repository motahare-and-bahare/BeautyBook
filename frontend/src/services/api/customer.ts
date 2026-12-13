import type { AuthUser } from './auth'
import { api } from './client'

export type BookingStatus =
  | 'confirmed'
  | 'completed'
  | 'cancelled_by_customer'
  | 'cancelled_by_owner'
  | 'no_show'

export interface BookingEventItem {
  id: string
  event_type: string
  actor_role: string
  note: string | null
  created_at: string
}

export interface BookingItem {
  id: string
  salon_id: string
  salon_name: string
  salon_slug: string
  salon_timezone: string
  service_id: string
  service_name: string
  duration_minutes: number
  buffer_after_minutes: number
  price_minor: number
  currency: string
  start_at: string
  end_at: string
  occupied_end_at: string
  status: BookingStatus
  notes: string | null
  cancellation_reason: string | null
  created_at: string
  updated_at: string
  events: BookingEventItem[]
}

export interface CustomerBookingStats {
  upcoming_count: number
  completed_count: number
  cancelled_count: number
  total_spent_minor: number
}

export interface CustomerBookingsResponse {
  stats: CustomerBookingStats
  items: BookingItem[]
}

export interface PublicServiceSummary {
  id: string
  name: string
  description: string
  duration_minutes: number
  buffer_after_minutes: number
  price_minor: number
  currency: string
}

export interface PublicSalonSummary {
  id: string
  slug: string
  name: string
  description: string
  city: string
  address: string
  phone: string
  timezone: string
  services: PublicServiceSummary[]
}

export interface AvailableSlot {
  start_at: string
  end_at: string
  local_time: string
}

export interface SalonAvailabilityResponse {
  salon_slug: string
  timezone: string
  date: string
  slots: AvailableSlot[]
}

export interface CreateBookingPayload {
  salon_id: string
  service_id: string
  start_at: string
  notes?: string
}

export interface UpdateProfilePayload {
  full_name?: string
  phone?: string | null
}

export const customerApi = {
  listBookings(scope: 'all' | 'upcoming' | 'past' | 'cancelled' = 'all'): Promise<CustomerBookingsResponse> {
    return api.get<CustomerBookingsResponse>(`/bookings?scope=${encodeURIComponent(scope)}`)
  },

  listSalons(): Promise<{ items: PublicSalonSummary[] }> {
    return api.get<{ items: PublicSalonSummary[] }>('/salons')
  },

  getAvailability(slug: string, serviceId: string, date: string): Promise<SalonAvailabilityResponse> {
    const params = new URLSearchParams({ service_id: serviceId, date })
    return api.get<SalonAvailabilityResponse>(`/salons/${encodeURIComponent(slug)}/availability?${params.toString()}`)
  },

  createBooking(payload: CreateBookingPayload, idempotencyKey: string): Promise<BookingItem> {
    return api.post<BookingItem>('/bookings', payload, {
      'Idempotency-Key': idempotencyKey,
    })
  },

  cancelBooking(id: string, reason?: string): Promise<BookingItem> {
    return api.post<BookingItem>(`/bookings/${encodeURIComponent(id)}/cancel`, reason ? { reason } : {})
  },

  rescheduleBooking(id: string, startAt: string): Promise<BookingItem> {
    return api.post<BookingItem>(`/bookings/${encodeURIComponent(id)}/reschedule`, {
      start_at: startAt,
    })
  },

  updateProfile(payload: UpdateProfilePayload): Promise<AuthUser> {
    return api.patch<AuthUser>('/account/profile', payload)
  },
}
