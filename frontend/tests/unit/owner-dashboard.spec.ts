import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import OwnerAvailabilityPage from '@/modules/owner-dashboard/pages/OwnerAvailabilityPage.vue'
import OwnerBookingsPage from '@/modules/owner-dashboard/pages/OwnerBookingsPage.vue'
import OwnerSalonPage from '@/modules/owner-dashboard/pages/OwnerSalonPage.vue'
import OwnerServicesPage from '@/modules/owner-dashboard/pages/OwnerServicesPage.vue'
import { ApiError } from '@/services/api/client'
import { ownerApi, type OwnerBookingItem } from '@/services/api/owner'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/services/api/owner', () => ({
  ownerApi: {
    getDashboard: vi.fn(),
    listBookings: vi.fn(),
    updateBookingStatus: vi.fn(),
    getSalon: vi.fn(),
    updateSalon: vi.fn(),
    listServices: vi.fn(),
    createService: vi.fn(),
    updateService: vi.fn(),
    getAvailability: vi.fn(),
    updateWorkingHours: vi.fn(),
    createTimeOff: vi.fn(),
    deleteTimeOff: vi.fn(),
  },
}))

const getDashboardMock = vi.mocked(ownerApi.getDashboard)
const listBookingsMock = vi.mocked(ownerApi.listBookings)
const updateStatusMock = vi.mocked(ownerApi.updateBookingStatus)
const getSalonMock = vi.mocked(ownerApi.getSalon)
const updateSalonMock = vi.mocked(ownerApi.updateSalon)
const listServicesMock = vi.mocked(ownerApi.listServices)
const createServiceMock = vi.mocked(ownerApi.createService)
const updateServiceMock = vi.mocked(ownerApi.updateService)
const getAvailabilityMock = vi.mocked(ownerApi.getAvailability)
const updateWorkingHoursMock = vi.mocked(ownerApi.updateWorkingHours)
const createTimeOffMock = vi.mocked(ownerApi.createTimeOff)
const deleteTimeOffMock = vi.mocked(ownerApi.deleteTimeOff)

const SALON = {
  id: 'salon-1',
  owner_user_id: 'owner-1',
  slug: 'negar-beauty',
  name: 'سالن زیبایی نگار',
  description: 'خدمات تخصصی مو و زیبایی',
  city: 'تهران',
  address: 'سعادت‌آباد',
  phone: '02188001122',
  timezone: 'Asia/Tehran',
  is_published: false,
  created_at: '2026-11-01T10:00:00Z',
}

const BOOKING: OwnerBookingItem = {
  id: 'bk-10',
  salon_id: 'salon-1',
  salon_slug: 'negar-beauty',
  salon_name: 'سالن زیبایی نگار',
  salon_timezone: 'Asia/Tehran',
  service_id: 'svc-1',
  service_name: 'رنگ و مش',
  duration_minutes: 90,
  buffer_after_minutes: 15,
  price_minor: 1200000,
  currency: 'IRT',
  start_at: '2026-12-20T09:00:00Z',
  end_at: '2026-12-20T10:30:00Z',
  occupied_end_at: '2026-12-20T10:45:00Z',
  status: 'confirmed',
  notes: null,
  cancellation_reason: null,
  created_at: '2026-12-10T10:00:00Z',
  updated_at: '2026-12-10T10:00:00Z',
  events: [],
  customer: {
    id: 'cust-1',
    full_name: 'سارا محمدی',
    phone: '09121112233',
  },
}

function setupEnv(path = '/owner/bookings') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({
    id: 'owner-1',
    full_name: 'نگار رضایی',
    email: 'negar@example.com',
    roles: ['salon_owner', 'customer'],
    status: 'active',
    created_at: '2026-11-01T10:00:00Z',
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: { template: '<div />' } },
      { path: '/bookings', name: 'customer-bookings', component: { template: '<div />' } },
      { path: '/account/profile', name: 'account-profile', component: { template: '<div />' } },
      { path: '/owner/bookings', name: 'owner-bookings', component: { template: '<div />' } },
      { path: '/owner/salon', name: 'owner-salon', component: { template: '<div />' } },
      { path: '/owner/services', name: 'owner-services', component: { template: '<div />' } },
      { path: '/owner/availability', name: 'owner-availability', component: { template: '<div />' } },
    ],
  })
  return { pinia, router, path }
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('owner bookings dashboard', () => {
  it('renders 4 KPIs, draft salon notice, booking row, and triggers status update', async () => {
    getDashboardMock.mockResolvedValue({
      salon: SALON,
      stats: {
        today_bookings: 1,
        upcoming_bookings: 2,
        active_services: 3,
        monthly_revenue_minor: 1200000,
      },
      status_breakdown: [
        { status: 'confirmed', count: 1 },
        { status: 'completed', count: 0 },
        { status: 'cancelled_by_customer', count: 0 },
        { status: 'cancelled_by_owner', count: 0 },
        { status: 'no_show', count: 0 },
      ],
    })
    listBookingsMock.mockResolvedValue({ items: [BOOKING] })
    updateStatusMock.mockResolvedValue({ ...BOOKING, status: 'completed' })

    const { pinia, router, path } = setupEnv('/owner/bookings')
    await router.push(path)
    await router.isReady()

    const wrapper = mount(OwnerBookingsPage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(wrapper.findAll('.stat-card')).toHaveLength(4)
    expect(wrapper.findAll('.stat-value').map((n) => n.text())).toEqual([
      '۱',
      '۲',
      '۳',
      '۱٬۲۰۰٬۰۰۰ تومان',
    ])
    expect(wrapper.text()).toContain('در حال حاضر در حالت پیش‌نویس است')
    expect(wrapper.text()).toContain('سارا محمدی')
    expect(wrapper.text()).toContain('رنگ و مش')
    expect(wrapper.text()).not.toContain('confirmed')

    const completeBtn = wrapper.findAll('button').find((b) => b.text() === 'تکمیل')
    await completeBtn!.trigger('click')
    await flushPromises()

    expect(updateStatusMock).toHaveBeenCalledWith('bk-10', 'completed')
  })

  it('shows forbidden error when non-owner hits owner dashboard', async () => {
    getDashboardMock.mockRejectedValueOnce(new ApiError(403, 'FORBIDDEN', 'Forbidden.', {}))
    listBookingsMock.mockRejectedValueOnce(new ApiError(403, 'FORBIDDEN', 'Forbidden.', {}))

    const { pinia, router, path } = setupEnv('/owner/bookings')
    await router.push(path)
    await router.isReady()

    const wrapper = mount(OwnerBookingsPage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain(
      'دسترسی به پنل سالن‌دار فقط برای صاحبان سالن مجاز است',
    )
  })
})

describe('owner salon, services, and availability pages', () => {
  it('loads and saves salon profile settings', async () => {
    getSalonMock.mockResolvedValue(SALON)
    updateSalonMock.mockResolvedValue({ ...SALON, name: 'سالن نگار ویرایش‌شده', is_published: true })

    const { pinia, router } = setupEnv('/owner/salon')
    await router.push('/owner/salon')
    await router.isReady()

    const wrapper = mount(OwnerSalonPage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    await wrapper.get('#salon-name').setValue('سالن نگار ویرایش‌شده')
    await wrapper.get('form.salon-form').trigger('submit')
    await flushPromises()

    expect(updateSalonMock).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('مشخصات سالن با موفقیت ذخیره شد.')
  })

  it('lists services, creates a new service, and toggles active status', async () => {
    const svc = {
      id: 'svc-1',
      salon_id: 'salon-1',
      name: 'کوتاهی مو',
      description: 'تخصصی',
      duration_minutes: 45,
      buffer_after_minutes: 10,
      price_minor: 450000,
      currency: 'IRT',
      is_active: true,
      created_at: '2026-11-01T10:00:00Z',
    }
    listServicesMock.mockResolvedValue({ items: [svc] })
    createServiceMock.mockResolvedValue({ ...svc, id: 'svc-2', name: 'شینیون' })
    updateServiceMock.mockResolvedValue({ ...svc, is_active: false })

    const { pinia, router } = setupEnv('/owner/services')
    await router.push('/owner/services')
    await router.isReady()

    const wrapper = mount(OwnerServicesPage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.text()).toContain('۴۵۰٬۰۰۰ تومان')

    await wrapper.get('[data-testid="add-service-btn"]').trigger('click')
    await wrapper.get('#svc-name').setValue('شینیون')
    await wrapper.get('#svc-price').setValue('850000')
    await wrapper.get('form.modal-form').trigger('submit')
    await flushPromises()

    expect(createServiceMock).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'شینیون',
        price_minor: 850000,
      }),
    )

    const toggleBtn = wrapper.findAll('button').find((b) => b.text() === 'غیرفعال‌سازی')
    await toggleBtn!.trigger('click')
    await flushPromises()
    expect(updateServiceMock).toHaveBeenCalledWith('svc-1', { is_active: false })
  })

  it('loads working hours and time-offs, saves schedule, and adds/deletes time-off', async () => {
    getAvailabilityMock.mockResolvedValue({
      timezone: 'Asia/Tehran',
      working_hours: [
        { day_of_week: 6, is_open: true, start_time: '09:30', end_time: '19:00' },
        { day_of_week: 5, is_open: false, start_time: '09:30', end_time: '19:00' },
      ],
      time_off: [
        {
          id: 'to-1',
          salon_id: 'salon-1',
          title: 'استراحت ظهر',
          start_at: '2026-12-22T09:30:00Z',
          end_at: '2026-12-22T11:30:00Z',
          created_at: '2026-12-01T09:00:00Z',
        },
      ],
    })
    updateWorkingHoursMock.mockResolvedValue({ working_hours: [] })
    createTimeOffMock.mockResolvedValue({
      id: 'to-2',
      salon_id: 'salon-1',
      title: 'تعطیلات',
      start_at: '2026-12-25T09:30:00Z',
      end_at: '2026-12-25T11:30:00Z',
      created_at: '2026-12-02T09:00:00Z',
    })
    deleteTimeOffMock.mockResolvedValue(undefined)

    const { pinia, router } = setupEnv('/owner/availability')
    await router.push('/owner/availability')
    await router.isReady()

    const wrapper = mount(OwnerAvailabilityPage, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(wrapper.findAll('.day-row')).toHaveLength(7)
    expect(wrapper.text()).toContain('استراحت ظهر')

    await wrapper.get('form.hours-form').trigger('submit')
    await flushPromises()
    expect(updateWorkingHoursMock).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('برنامه هفتگی سالن ذخیره شد.')

    await wrapper.get('#to-title').setValue('تعطیلات')
    await wrapper.get('form.timeoff-form').trigger('submit')
    await flushPromises()
    expect(createTimeOffMock).toHaveBeenCalledTimes(1)

    const removeBtn = wrapper.findAll('button').find((b) => b.text() === 'حذف')
    await removeBtn!.trigger('click')
    await flushPromises()
    expect(deleteTimeOffMock).toHaveBeenCalledWith('to-1')
  })
})
