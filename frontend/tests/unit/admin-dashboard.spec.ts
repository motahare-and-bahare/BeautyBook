import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AdminDashboardPage from '@/modules/admin/pages/AdminDashboardPage.vue'
import { adminApi } from '@/services/api/admin'

// jsdom has no canvas implementation, so the chart constructor is replaced with a no-op. The
// page's own data flow is still exercised.
vi.mock('chart.js/auto', () => ({
  default: class {
    destroy(): void {
      // no-op
    }
  },
}))

vi.mock('@/services/api/admin', () => ({
  adminApi: {
    getDashboard: vi.fn(),
    listUsers: vi.fn(),
  },
  DEFAULT_PAGE_SIZE: 20,
}))

const getDashboardMock = vi.mocked(adminApi.getDashboard)

const DASHBOARD = {
  stats: {
    active_users: 3,
    pending_salon_owners: 2,
    active_services: 0,
    open_tickets: 0,
  },
  user_growth: [
    { month: '2026-11', count: 1 },
    { month: '2026-12', count: 2 },
  ],
  role_breakdown: [
    { role: 'customer', count: 2 },
    { role: 'salon_owner', count: 1 },
    { role: 'admin', count: 1 },
  ],
}

function buildRouter() {
  const paths = ['/', '/admin', '/admin/users', '/admin/salons', '/admin/settings', '/admin/profile']
  return createRouter({
    history: createMemoryHistory(),
    routes: paths.map((path) => ({ path, component: { template: '<div />' } })),
  })
}

async function mountPage() {
  const router = buildRouter()
  await router.push('/admin')
  await router.isReady()

  const wrapper = mount(AdminDashboardPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  getDashboardMock.mockReset()
})

describe('administrator dashboard', () => {
  it('renders four stat cards from the API response', async () => {
    getDashboardMock.mockResolvedValue(DASHBOARD)

    const wrapper = await mountPage()

    const cards = wrapper.findAll('.stat-card')
    expect(cards).toHaveLength(4)
    expect(getDashboardMock).toHaveBeenCalledTimes(1)

    const text = wrapper.text()
    expect(text).toContain('کاربران فعال')
    expect(text).toContain('صاحبان سالن در انتظار تأیید')
    expect(text).toContain('خدمات فعال')
    expect(text).toContain('تیکت‌های باز')
    expect(wrapper.findAll('.stat-value').map((node) => node.text())).toEqual([
      '۳',
      '۲',
      '۰',
      '۰',
    ])
  })

  it('shows a loading state until the stats arrive', async () => {
    getDashboardMock.mockReturnValue(new Promise(() => {}))
    const router = buildRouter()
    await router.push('/admin')
    await router.isReady()

    const wrapper = mount(AdminDashboardPage, { global: { plugins: [router] } })
    await wrapper.vm.$nextTick()

    expect(wrapper.get('[role="status"]').text()).toContain('در حال دریافت آمار داشبورد')
    expect(wrapper.find('.stat-card').exists()).toBe(false)
  })

  it('renders both charts and the dashboard heading', async () => {
    getDashboardMock.mockResolvedValue(DASHBOARD)

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('داشبورد')
    expect(wrapper.findAll('canvas')).toHaveLength(2)
    expect(wrapper.text()).toContain('روند رشد کاربران')
    expect(wrapper.text()).toContain('وضعیت نقش کاربران')
  })

  it('shows a retry action when the request fails', async () => {
    getDashboardMock.mockRejectedValueOnce(new Error('network down'))

    const wrapper = await mountPage()

    expect(wrapper.get('[role="alert"]').text()).toContain('ارتباط با سرور برقرار نشد')
    expect(wrapper.find('.stat-card').exists()).toBe(false)
  })
})
