import { createRouter, createWebHistory, type Router } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import AdminDashboardPage from '@/modules/admin/pages/AdminDashboardPage.vue'
import AdminSectionPlaceholder from '@/modules/admin/pages/AdminSectionPlaceholder.vue'
import LoginPage from '@/modules/auth/pages/LoginPage.vue'
import RegisterCustomerPage from '@/modules/auth/pages/RegisterCustomerPage.vue'

const ADMIN_ONLY = { requiresAuth: true, roles: ['admin'] }

const DEFAULT_TITLE = 'بیوتی‌بوک | رزرو آنلاین سالن زیبایی'

const routes = [
  { path: '/', redirect: { name: 'login' } },
  { path: '/login', name: 'login', component: LoginPage, meta: { title: 'ورود به بیوتی‌بوک' } },
  {
    path: '/register',
    name: 'register',
    component: RegisterCustomerPage,
    meta: { title: 'ورود به بیوتی‌بوک' },
  },
  {
    path: '/admin',
    name: 'admin-dashboard',
    component: AdminDashboardPage,
    meta: { ...ADMIN_ONLY, title: 'داشبورد | بیوتی‌بوک' },
  },
  {
    path: '/admin/users',
    name: 'admin-users',
    component: () => import('@/modules/admin/pages/AdminUsersPage.vue'),
    meta: { ...ADMIN_ONLY, title: 'مدیریت کاربران | بیوتی‌بوک' },
  },
  {
    path: '/admin/salons',
    name: 'admin-salons',
    component: AdminSectionPlaceholder,
    props: {
      title: 'مدیریت سالن‌ها',
      description: 'بررسی، تأیید و مدیریت سالن‌های ثبت‌شده در بیوتی‌بوک.',
    },
    meta: { ...ADMIN_ONLY, title: 'مدیریت سالن‌ها | بیوتی‌بوک' },
  },
  {
    path: '/admin/settings',
    name: 'admin-settings',
    component: AdminSectionPlaceholder,
    props: {
      title: 'تنظیمات',
      description: 'تنظیمات پلتفرم و پیکربندی سامانهٔ مدیریت.',
    },
    meta: { ...ADMIN_ONLY, title: 'تنظیمات | بیوتی‌بوک' },
  },
  {
    path: '/admin/profile',
    name: 'admin-profile',
    component: AdminSectionPlaceholder,
    props: {
      title: 'پروفایل',
      description: 'اطلاعات حساب مدیر و امنیت ورود.',
    },
    meta: { ...ADMIN_ONLY, title: 'پروفایل | بیوتی‌بوک' },
  },
  { path: '/forbidden', name: 'forbidden', component: () => import('@/modules/auth/pages/ForbiddenPage.vue') },
]

/**
 * Build an independent router instance.
 *
 * A factory keeps tests isolated: each test gets its own history and navigation state while the
 * route table and guards stay identical to production.
 */
export function createAppRouter(): Router {
  const router = createRouter({
    history: createWebHistory(import.meta.env.BASE_URL),
    routes,
  })

  /**
   * Keep the browser tab title in sync with the active screen. The static title in `index.html`
   * matches the login screen so the tab never flashes a generic title before the router is ready.
   */
  router.afterEach((to) => {
    document.title = (to.meta.title as string | undefined) ?? DEFAULT_TITLE
  })

  /**
   * Authentication and role gate for protected routes.
   *
   * The backend re-checks both the session and the role on every request, so this guard only
   * decides what to render: an unauthenticated visitor is sent to login with a safe return path,
   * and a signed-in user without the required role sees the 403 page.
   */
  router.beforeEach(async (to) => {
    if (!to.meta.requiresAuth) {
      return true
    }

    const auth = useAuthStore()
    await auth.ensureLoaded()

    if (!auth.user) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }

    const requiredRoles = (to.meta.roles as string[] | undefined) ?? []
    if (requiredRoles.length > 0 && !requiredRoles.some((role) => auth.hasRole(role))) {
      return {
        name: 'forbidden',
        query: { required: requiredRoles.join(','), from: to.fullPath },
      }
    }

    return true
  })

  return router
}

const router = createAppRouter()

export default router
