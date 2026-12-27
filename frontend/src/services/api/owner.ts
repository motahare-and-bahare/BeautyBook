import { api } from './client'
import type { BookingItem, BookingStatus } from './customer'

export interface OwnerSalon {
  id: string
  owner_user_id: string
  slug: string
  name: string
  description: string
  city: string
  address: string
  phone: string
  timezone: string
  is_published: boolean
  created_at: string
}

export interface OwnerDashboardStats {
  today_bookings: number
  upcoming_bookings: number
  active_services: number
  monthly_revenue_minor: number
}

export interface OwnerStatusBreakdown {
  status: BookingStatus
  count: number
}

export interface OwnerDashboardResponse {
  salon: OwnerSalon
  stats: OwnerDashboardStats
  status_breakdown: OwnerStatusBreakdown[]
}

export interface OwnerBookingItem extends BookingItem {
  customer: {
    id: string
    full_name: string
    phone: string | null
  }
}

export interface OwnerService {
  id: string
  salon_id: string
  name: string
  description: string
  duration_minutes: number
  buffer_after_minutes: number
  price_minor: number
  currency: string
  is_active: boolean
  created_at: string
}

export interface WorkingHourEntry {
  day_of_week: number
  is_open: boolean
  start_time: string
  end_time: string
}

export interface TimeOffEntry {
  id: string
  salon_id: string
  title: string
  start_at: string
  end_at: string
  created_at: string
}

export interface OwnerAvailabilityResponse {
  timezone: string
  working_hours: WorkingHourEntry[]
  time_off: TimeOffEntry[]
}

export const ownerApi = {
  getDashboard(): Promise<OwnerDashboardResponse> {
    return api.get<OwnerDashboardResponse>('/owner/dashboard')
  },

  listBookings(status = 'all'): Promise<{ items: OwnerBookingItem[] }> {
    const params = new URLSearchParams({ status })
    return api.get<{ items: OwnerBookingItem[] }>(`/owner/bookings?${params.toString()}`)
  },

  updateBookingStatus(
    id: string,
    status: 'completed' | 'no_show' | 'cancelled_by_owner',
    reason?: string,
  ): Promise<OwnerBookingItem> {
    return api.post<OwnerBookingItem>(`/owner/bookings/${encodeURIComponent(id)}/status`, {
      status,
      ...(reason ? { reason } : {}),
    })
  },

  getSalon(): Promise<OwnerSalon> {
    return api.get<OwnerSalon>('/owner/salon')
  },

  updateSalon(payload: {
    name: string
    description: string
    city: string
    address: string
    phone: string
    timezone: string
    is_published: boolean
  }): Promise<OwnerSalon> {
    return api.put<OwnerSalon>('/owner/salon', payload)
  },

  listServices(): Promise<{ items: OwnerService[] }> {
    return api.get<{ items: OwnerService[] }>('/owner/services')
  },

  createService(payload: {
    name: string
    description: string
    duration_minutes: number
    buffer_after_minutes: number
    price_minor: number
    is_active: boolean
  }): Promise<OwnerService> {
    return api.post<OwnerService>('/owner/services', payload)
  },

  updateService(
    id: string,
    payload: Partial<{
      name: string
      description: string
      duration_minutes: number
      buffer_after_minutes: number
      price_minor: number
      is_active: boolean
    }>,
  ): Promise<OwnerService> {
    return api.patch<OwnerService>(`/owner/services/${encodeURIComponent(id)}`, payload)
  },

  getAvailability(): Promise<OwnerAvailabilityResponse> {
    return api.get<OwnerAvailabilityResponse>('/owner/availability')
  },

  updateWorkingHours(workingHours: WorkingHourEntry[]): Promise<{ working_hours: WorkingHourEntry[] }> {
    return api.put<{ working_hours: WorkingHourEntry[] }>('/owner/working-hours', {
      working_hours: workingHours,
    })
  },

  createTimeOff(payload: { title: string; start_at: string; end_at: string }): Promise<TimeOffEntry> {
    return api.post<TimeOffEntry>('/owner/time-off', payload)
  },

  deleteTimeOff(id: string): Promise<void> {
    return api.delete(`/owner/time-off/${encodeURIComponent(id)}`)
  },
}
