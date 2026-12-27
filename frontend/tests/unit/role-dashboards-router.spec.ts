import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import router from '@/router'
import { authApi } from '@/services/api/auth'
import { ApiError } from '@/services/api/client'

vi.mock('@/services/api/auth', () => ({
  authApi: {
    registerCustomer: vi.fn(),
    login: vi.fn(),
    me: vi.fn(),
  },
}))

const meMock = vi.mocked(authApi.me)

const CUSTOMER = {
  id: '3c59dc48-8f14-4c1b-9b7a-0f3c2d4e5f61',
  full_name: 'سارا محمدی',
  email: 'sara@example.com',
  roles: ['customer'],
  status: 'active',
  created_at: '2026-11-25T10:15:30Z',
}

const OWNER = {
  ...CUSTOMER,
  id: '4d60ed59-8f14-4c1b-9b7a-0f3c2d4e5f62',
  full_name: 'نگار رضایی',
  email: 'negar@example.com',
  roles: ['salon_owner', 'customer'],
}

const ADMIN_ONLY = {
  ...CUSTOMER,
  id: '8f14e45f-ea2f-4c1b-9b7a-1f3c2d4e5f60',
  full_name: 'مینا ادمین',
  email: 'admin@beautybook.com',
  roles: ['admin'],
}

beforeEach(async () => {
  setActivePinia(createPinia())
  meMock.mockReset()
  await router.replace('/login')
})

describe('customer and salon owner route guards', () => {
  it('redirects guests from /bookings and /owner/bookings to login with redirect query', async () => {
    meMock.mockRejectedValue(new ApiError(401, 'UNAUTHENTICATED', 'Authentication required.', {}))

    await router.push('/bookings')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/bookings')

    await router.push('/owner/bookings')
    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/owner/bookings')
  })

  it('allows a customer into /bookings and /account/profile but blocks /owner/*', async () => {
    meMock.mockResolvedValue(CUSTOMER)

    await router.push('/bookings')
    expect(router.currentRoute.value.name).toBe('customer-bookings')

    await router.push('/account/profile')
    expect(router.currentRoute.value.name).toBe('account-profile')

    await router.push('/owner/bookings')
    expect(router.currentRoute.value.name).toBe('forbidden')

    await router.push('/owner/services')
    expect(router.currentRoute.value.name).toBe('forbidden')
  })

  it('allows a salon owner into all /owner/* sections and redirects /owner to /owner/bookings', async () => {
    meMock.mockResolvedValue(OWNER)

    await router.push('/owner')
    expect(router.currentRoute.value.name).toBe('owner-bookings')

    await router.push('/owner/salon')
    expect(router.currentRoute.value.name).toBe('owner-salon')

    await router.push('/owner/services')
    expect(router.currentRoute.value.name).toBe('owner-services')

    await router.push('/owner/availability')
    expect(router.currentRoute.value.name).toBe('owner-availability')
  })

  it('blocks a salon owner without admin role from /admin and blocks an admin without salon_owner from /owner/*', async () => {
    meMock.mockResolvedValue(OWNER)
    await router.push('/admin')
    expect(router.currentRoute.value.name).toBe('forbidden')

    setActivePinia(createPinia())
    meMock.mockResolvedValue(ADMIN_ONLY)
    await router.push('/owner/bookings')
    expect(router.currentRoute.value.name).toBe('forbidden')
  })
})
