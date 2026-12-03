import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AdminUsersPage from '@/modules/admin/pages/AdminUsersPage.vue'
import { adminApi, DEFAULT_PAGE_SIZE, type AdminUser } from '@/services/api/admin'
import { ApiError } from '@/services/api/client'

vi.mock('@/services/api/admin', async () => {
  const actual = await vi.importActual<typeof import('@/services/api/admin')>('@/services/api/admin')
  return { ...actual, adminApi: { listUsers: vi.fn() } }
})

const listUsersMock = vi.mocked(adminApi.listUsers)

const ADMIN: AdminUser = {
  id: '8f14e45f-ea2f-4c1b-9b7a-1f3c2d4e5f60',
  full_name: 'Mina Admin',
  email: 'admin@beautybook.com',
  roles: ['admin', 'customer'],
  status: 'active',
  created_at: '2026-11-25T10:15:30Z',
}

const OWNER: AdminUser = {
  id: '3c59dc48-8f14-4c1b-9b7a-0f3c2d4e5f61',
  full_name: 'Sara Owner',
  email: 'sara@example.com',
  phone: '09121234567',
  roles: ['customer', 'salon_owner'],
  status: 'pending_approval',
  created_at: '2026-11-24T09:00:00Z',
}

function buildRouter() {
  const paths = ['/', '/admin', '/admin/users', '/admin/salons', '/admin/settings', '/admin/profile']
  return createRouter({
    history: createMemoryHistory(),
    routes: paths.map((path) => ({ path, component: { template: '<div />' } })),
  })
}

async function mountPage(): Promise<VueWrapper> {
  const router = buildRouter()
  await router.push('/admin/users')
  await router.isReady()
  return mount(AdminUsersPage, { global: { plugins: [router] } })
}

async function mountLoaded(): Promise<VueWrapper> {
  const wrapper = await mountPage()
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  listUsersMock.mockReset()
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('admin user list page', () => {
  it('shows each account with Persian role and status labels', async () => {
    listUsersMock.mockResolvedValue({ items: [OWNER, ADMIN], next_cursor: null })

    const wrapper = await mountLoaded()

    expect(listUsersMock).toHaveBeenCalledWith({ limit: DEFAULT_PAGE_SIZE })
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0]?.text()).toContain('sara@example.com')
    expect(rows[0]?.text()).toContain('سالن‌دار')
    expect(rows[0]?.text()).toContain('در انتظار تأیید')
    expect(rows[0]?.text()).toContain('09121234567')
    expect(rows[1]?.text()).toContain('admin@beautybook.com')
    expect(rows[1]?.text()).toContain('مدیر')

    // Enum values stay in the API; the page renders Persian labels.
    expect(wrapper.text()).not.toContain('salon_owner')
    expect(wrapper.text()).not.toContain('pending_approval')
  })

  it('renders the table headers and shows a loading state until the page arrives', async () => {
    listUsersMock.mockReturnValue(new Promise(() => {}))

    const wrapper = await mountPage()
    await wrapper.vm.$nextTick()

    expect(wrapper.get('[role="status"]').text()).toContain('در حال دریافت فهرست کاربران')
    expect(wrapper.find('table').exists()).toBe(false)
  })

  it('renders the Persian column headers for the account table', async () => {
    listUsersMock.mockResolvedValue({ items: [ADMIN], next_cursor: null })

    const wrapper = await mountLoaded()

    const headers = wrapper.findAll('thead th').map((node) => node.text())
    expect(headers).toEqual(['نام', 'ایمیل', 'شماره تماس', 'نقش‌ها', 'وضعیت', 'تاریخ عضویت'])
    expect(wrapper.text()).toContain('1 کاربر نمایش داده شد.')
  })

  it('shows a Persian empty state when there are no accounts', async () => {
    listUsersMock.mockResolvedValue({ items: [], next_cursor: null })

    const wrapper = await mountLoaded()

    expect(wrapper.text()).toContain('هنوز هیچ کاربری ثبت نشده است.')
    expect(wrapper.find('table').exists()).toBe(false)
  })

  it('shows a Persian error state and can retry', async () => {
    listUsersMock.mockRejectedValueOnce(new ApiError(403, 'FORBIDDEN', 'Not allowed.', {}))
    const wrapper = await mountLoaded()

    expect(wrapper.get('[role="alert"]').text()).toContain(
      'دسترسی به فهرست کاربران فقط برای مدیران مجاز است.',
    )

    listUsersMock.mockResolvedValueOnce({ items: [ADMIN], next_cursor: null })
    await wrapper.get('.retry').trigger('click')
    await flushPromises()

    expect(listUsersMock).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  })

  it('loads the next page with the cursor from the server', async () => {
    listUsersMock
      .mockResolvedValueOnce({ items: [OWNER], next_cursor: 'cursor-2' })
      .mockResolvedValueOnce({ items: [ADMIN], next_cursor: null })

    const wrapper = await mountLoaded()
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)

    await wrapper.get('.more button').trigger('click')
    await flushPromises()

    expect(listUsersMock).toHaveBeenLastCalledWith({
      limit: DEFAULT_PAGE_SIZE,
      cursor: 'cursor-2',
    })
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.find('.more').exists()).toBe(false)
  })

  it('exports every page to a CSV file with phone numbers', async () => {
    listUsersMock
      .mockResolvedValueOnce({ items: [OWNER], next_cursor: null })
      .mockResolvedValueOnce({ items: [OWNER], next_cursor: 'cursor-2' })
      .mockResolvedValueOnce({ items: [ADMIN], next_cursor: null })

    const createObjectURL = vi.fn((_blob: Blob) => 'blob:users')
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL: vi.fn() })
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    const wrapper = await mountLoaded()
    await wrapper.get('.export').trigger('click')
    await flushPromises()

    // The initial page is followed by a cursor walk with the largest supported page size.
    expect(listUsersMock).toHaveBeenNthCalledWith(2, { limit: 100, cursor: null })
    expect(listUsersMock).toHaveBeenNthCalledWith(3, { limit: 100, cursor: 'cursor-2' })
    expect(clickSpy).toHaveBeenCalled()

    const blob = createObjectURL.mock.calls[0]?.[0] as Blob
    expect(blob.type).toContain('text/csv')
    const text = await blob.text()
    expect(text).toContain('شماره تماس')
    expect(text).toContain('sara@example.com')
    expect(text).toContain('09121234567')
    expect(text).toContain('سالن‌دار')
    expect(text).toContain('admin@beautybook.com')
  })

  it('does not offer a next page when the server says there is none', async () => {
    listUsersMock.mockResolvedValue({ items: [ADMIN], next_cursor: null })

    const wrapper = await mountLoaded()

    expect(wrapper.find('.more').exists()).toBe(false)
  })
})
