import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import CustomerBookingsPage from '@/modules/customer-dashboard/pages/CustomerBookingsPage.vue'
import CustomerProfilePage from '@/modules/customer-dashboard/pages/CustomerProfilePage.vue'
import { ApiError } from '@/services/api/client'
import { customerApi, type BookingItem } from '@/services/api/customer'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/services/api/customer', () => ({
  customerApi: {
    listBookings: vi.fn(),
    listSalons: vi.fn(),
    getAvailability: vi.fn(),
    createBooking: vi.fn(),
    cancelBooking: vi.fn(),
    rescheduleBooking: vi.fn(),
    updateProfile: vi.fn(),
  },
}))

const listBookingsMock = vi.mocked(customerApi.listBookings)
const listSalonsMock = vi.mocked(customerApi.listSalons)
const getAvailabilityMock = vi.mocked(customerApi.getAvailability)
const createBookingMock = vi.mocked(customerApi.createBooking)
const cancelBookingMock = vi.mocked(customerApi.cancelBooking)
const updateProfileMock = vi.mocked(customerApi.updateProfile)

const FUTURE_START = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000).toISOString()
const FUTURE_END = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000 + 60 * 60 * 1000).toISOString()

const SAMPLE_BOOKINGS: BookingItem[] = [
  {
    id: 'bk-1',
    salon_id: 'salon-1',
    salon_slug: 'negar-beauty',
    salon_name: 'سالن زیبایی نگار',
    salon_timezone: 'Asia/Tehran',
    service_id: 'svc-1',
    service_name: 'کوتاهی و براشینگ تخصصی',
    duration_minutes: 60,
    buffer_after_minutes: 10,
    price_minor: 650000,
    currency: 'IRT',
    start_at: FUTURE_START,
    end_at: FUTURE_END,
    occupied_end_at: FUTURE_END,
    status: 'confirmed',
    notes: 'لطفاً سشوار ملایم',
    cancellation_reason: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    events: [
      {
        id: 'ev-1',
        event_type: 'created',
        actor_role: 'customer',
        note: 'ثبت نوبت توسط مشتری',
        created_at: '2026-12-01T10:00:00Z',
      },
    ],
  },
  {
    id: 'bk-2',
    salon_id: 'salon-2',
    salon_slug: 'elham-hair',
    salon_name: 'آتلیه موی الهام',
    salon_timezone: 'Asia/Tehran',
    service_id: 'svc-2',
    service_name: 'احیا و کراتین مو',
    duration_minutes: 120,
    buffer_after_minutes: 15,
    price_minor: 1800000,
    currency: 'IRT',
    start_at: '2026-11-10T10:00:00Z',
    end_at: '2026-11-10T12:00:00Z',
    occupied_end_at: '2026-11-10T12:15:00Z',
    status: 'completed',
    notes: null,
    cancellation_reason: null,
    created_at: '2026-11-05T10:00:00Z',
    updated_at: '2026-11-10T12:15:00Z',
    events: [],
  },
]

function buildRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: { template: '<div />' } },
      { path: '/bookings', name: 'customer-bookings', component: { template: '<div />' } },
      { path: '/account/profile', name: 'account-profile', component: { template: '<div />' } },
    ],
  })
}

async function mountBookings() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 'cust-1',
    full_name: 'سارا محمدی',
    email: 'sara@example.com',
    phone: '09121112233',
    roles: ['customer'],
    status: 'active',
    created_at: '2026-11-01T10:00:00Z',
  })

  const router = buildRouter()
  await router.push('/bookings')
  await router.isReady()

  const wrapper = mount(CustomerBookingsPage, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('customer bookings dashboard', () => {
  it('renders 4 KPI cards with Persian numbers and renders bookings without raw enums', async () => {
    listBookingsMock.mockResolvedValue({
      items: SAMPLE_BOOKINGS,
      stats: {
        upcoming_count: 1,
        completed_count: 1,
        cancelled_count: 0,
        total_spent_minor: 1800000,
      },
    })

    const wrapper = await mountBookings()

    expect(wrapper.findAll('.stat-card')).toHaveLength(4)
    expect(wrapper.findAll('.stat-value').map((n) => n.text())).toEqual([
      '۱',
      '۱',
      '۰',
      '۱٬۸۰۰٬۰۰۰ تومان',
    ])
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.text()).toContain('کوتاهی و براشینگ تخصصی')
    expect(wrapper.text()).toContain('تأییدشده')
    expect(wrapper.text()).toContain('تکمیل‌شده')
    expect(wrapper.text()).not.toContain('confirmed')
    expect(wrapper.text()).not.toContain('completed')
  })

  it('filters bookings by tab and search query, and opens/closes the detail drawer', async () => {
    listBookingsMock.mockResolvedValue({
      items: SAMPLE_BOOKINGS,
      stats: { upcoming_count: 1, completed_count: 1, cancelled_count: 0, total_spent_minor: 1800000 },
    })

    const wrapper = await mountBookings()

    const tabs = wrapper.findAll('[role="tab"]')
    await tabs[1]!.trigger('click') // پیشِ‌رو
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.text()).toContain('سالن زیبایی نگار')

    await tabs[0]!.trigger('click') // همه
    await wrapper.get('.search-input').setValue('الهام')
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.text()).toContain('آتلیه موی الهام')

    await wrapper.get('.search-input').setValue('')
    await wrapper.findAll('.action-link')[0]!.trigger('click') // جزئیات
    expect(wrapper.find('aside[role="dialog"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('لطفاً سشوار ملایم')

    await wrapper.get('aside[role="dialog"] .close-btn').trigger('click')
    expect(wrapper.find('aside[role="dialog"]').exists()).toBe(false)
  })

  it('creates a new booking with an Idempotency-Key and handles cancellation', async () => {
    listBookingsMock.mockResolvedValue({
      items: SAMPLE_BOOKINGS,
      stats: { upcoming_count: 1, completed_count: 1, cancelled_count: 0, total_spent_minor: 1800000 },
    })
    listSalonsMock.mockResolvedValue({
      items: [
        {
          id: 'salon-1',
          slug: 'negar-beauty',
          name: 'سالن زیبایی نگار',
          description: 'خدمات تخصصی مو و زیبایی',
          city: 'تهران',
          address: 'سعادت‌آباد',
          phone: '02188001122',
          timezone: 'Asia/Tehran',
          services: [
            {
              id: 'svc-1',
              name: 'کوتاهی و براشینگ تخصصی',
              description: 'کوتاهی و براشینگ تخصصی',
              duration_minutes: 60,
              buffer_after_minutes: 10,
              price_minor: 650000,
              currency: 'IRT',
            },
          ],
        },
      ],
    })
    getAvailabilityMock.mockResolvedValue({
      salon_slug: 'negar-beauty',
      timezone: 'Asia/Tehran',
      date: '2026-12-20',
      slots: [{ start_at: FUTURE_START, end_at: FUTURE_END, local_time: '۱۰:۰۰' }],
    })
    createBookingMock.mockResolvedValue(SAMPLE_BOOKINGS[0]!)
    cancelBookingMock.mockResolvedValue({ ...SAMPLE_BOOKINGS[0]!, status: 'cancelled_by_customer' })

    const wrapper = await mountBookings()

    await wrapper.get('[data-testid="new-booking-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
    await wrapper.get('.modal-form').trigger('submit')
    await flushPromises()

    expect(createBookingMock).toHaveBeenCalledTimes(1)
    const [payload, idempotencyKey] = createBookingMock.mock.calls[0]!
    expect(payload.salon_id).toBe('salon-1')
    expect(payload.service_id).toBe('svc-1')
    expect(payload.start_at).toBe(FUTURE_START)
    expect(typeof idempotencyKey).toBe('string')
    expect(idempotencyKey.length).toBeGreaterThan(5)

    // Cancel first booking
    const cancelBtn = wrapper.findAll('button').find((b) => b.text() === 'لغو')
    expect(cancelBtn).toBeDefined()
    await cancelBtn!.trigger('click')
    await wrapper.get('[aria-labelledby="cancel-title"] form').trigger('submit')
    await flushPromises()
    expect(cancelBookingMock).toHaveBeenCalledWith('bk-1', undefined)
  })

  it('shows Persian error alert and retry button when loading fails', async () => {
    listBookingsMock.mockRejectedValueOnce(new ApiError(500, 'INTERNAL', 'boom', {}))
    const wrapper = await mountBookings()

    expect(wrapper.get('[role="alert"]').text()).toContain('دریافت فهرست نوبت‌ها ناموفق بود')

    listBookingsMock.mockResolvedValueOnce({
      items: [],
      stats: { upcoming_count: 0, completed_count: 0, cancelled_count: 0, total_spent_minor: 0 },
    })
    await wrapper.get('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('هنوز نوبتی ثبت نکرده‌اید')
  })
})

describe('customer profile page', () => {
  it('loads signed-in profile and saves changes', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const auth = useAuthStore()
    auth.setUser({
      id: 'cust-1',
      full_name: 'سارا محمدی',
      email: 'sara@example.com',
      phone: '09121112233',
      roles: ['customer'],
      status: 'active',
      created_at: '2026-11-01T10:00:00Z',
    })
    updateProfileMock.mockResolvedValue({
      ...auth.user!,
      full_name: 'سارا محمدی راد',
      phone: '09129998877',
    })

    const router = buildRouter()
    await router.push('/account/profile')
    await router.isReady()

    const wrapper = mount(CustomerProfilePage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    await wrapper.get('#profile-name').setValue('سارا محمدی راد')
    await wrapper.get('#profile-phone').setValue('09129998877')
    await wrapper.get('form.profile-form').trigger('submit')
    await flushPromises()

    expect(updateProfileMock).toHaveBeenCalledWith({
      full_name: 'سارا محمدی راد',
      phone: '09129998877',
    })
    expect(wrapper.text()).toContain('اطلاعات پروفایل با موفقیت ذخیره شد.')
  })
})
