<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getActivePinia } from 'pinia'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  eyebrow?: string
  title: string
  subtitle?: string
}>()

const route = useRoute()
const router = useRouter()
const auth = getActivePinia() ? useAuthStore() : null
const sidebarOpen = ref(false)
const signingOut = ref(false)

const currentUser = computed(() => auth?.user ?? null)
const hasCustomerRole = computed(() => auth?.hasRole('customer') ?? false)
const hasAdminRole = computed(() => auth?.hasRole('admin') ?? false)

watch(
  () => route.fullPath,
  () => {
    sidebarOpen.value = false
  },
)

const NAV = [
  { to: '/owner/bookings', label: 'نمای کلی و نوبت‌ها', icon: 'calendar' },
  { to: '/owner/salon', label: 'پروفایل سالن', icon: 'store' },
  { to: '/owner/services', label: 'خدمات و تعرفه‌ها', icon: 'scissors' },
  { to: '/owner/availability', label: 'ساعات کاری و مرخصی', icon: 'clock' },
] as const

const ICONS: Record<string, string> = {
  calendar:
    'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z',
  store: 'M3 9l1.5-5h15L21 9M4 9v11h16V9M9 20v-6h6v6',
  scissors:
    'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12',
  clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
}

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}

async function handleLogout(): Promise<void> {
  if (!auth || signingOut.value) return
  signingOut.value = true
  try {
    await auth.logout()
    await router.push({ name: 'login' })
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <div class="owner-shell">
    <div v-if="sidebarOpen" class="overlay" @click="sidebarOpen = false"></div>

    <aside
      id="owner-sidebar"
      class="sidebar"
      :class="{ 'sidebar--open': sidebarOpen }"
      aria-label="منوی پنل سالن‌دار"
    >
      <div class="sidebar-top">
        <RouterLink class="brand" to="/owner/bookings">
          <span class="brand-mark" aria-hidden="true">B</span>
          <span class="brand-name">BeautyBook</span>
        </RouterLink>
        <button
          class="sidebar-close"
          type="button"
          aria-label="بستن منو"
          @click="sidebarOpen = false"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
        </button>
      </div>

      <nav class="nav" aria-label="بخش‌های پنل سالن‌دار">
        <p class="nav-heading">مدیریت سالن</p>
        <RouterLink
          v-for="item in NAV"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          :class="{ 'nav-link--active': isActive(item.to) }"
          :aria-current="isActive(item.to) ? 'page' : undefined"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path :d="ICONS[item.icon]" />
          </svg>
          <span>{{ item.label }}</span>
        </RouterLink>

        <p class="nav-heading nav-heading--spaced">حساب کاربری</p>
        <RouterLink to="/account/profile" class="nav-link">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.user" /></svg>
          <span>پروفایل شخصی</span>
        </RouterLink>
        <RouterLink v-if="hasCustomerRole" to="/bookings" class="nav-link">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.calendar" /></svg>
          <span>پنل نوبت‌های مشتری</span>
        </RouterLink>
        <RouterLink v-if="hasAdminRole" to="/admin" class="nav-link">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.shield" /></svg>
          <span>پنل مدیریت</span>
        </RouterLink>
      </nav>

      <div class="sidebar-footer">
        <button
          v-if="currentUser"
          class="sidebar-logout"
          type="button"
          :disabled="signingOut"
          @click="handleLogout"
        >
          {{ signingOut ? 'در حال خروج…' : 'خروج از حساب' }}
        </button>
      </div>
    </aside>

    <div class="shell-main">
      <header class="mobile-bar">
        <button
          class="menu-button"
          type="button"
          aria-controls="owner-sidebar"
          :aria-expanded="sidebarOpen"
          aria-label="باز کردن منو"
          @click="sidebarOpen = true"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M3 6h18M3 12h18M3 18h18" />
          </svg>
        </button>
        <span class="mobile-brand">BeautyBook</span>
        <button
          v-if="currentUser"
          class="logout-inline logout-inline--compact"
          type="button"
          :disabled="signingOut"
          @click="handleLogout"
        >
          {{ signingOut ? 'خروج…' : 'خروج' }}
        </button>
      </header>

      <header class="topbar" aria-label="نوار بالای پنل سالن‌دار">
        <nav class="breadcrumb" aria-label="مسیر صفحه">
          <RouterLink to="/owner/bookings">پنل سالن‌دار</RouterLink>
          <span class="sep" aria-hidden="true">/</span>
          <span aria-current="page">{{ props.title }}</span>
        </nav>

        <div v-if="currentUser" class="topbar-user">
          <RouterLink class="user-link" to="/account/profile">
            <span class="user-name">{{ currentUser.full_name }}</span>
          </RouterLink>
          <button
            class="logout-inline"
            type="button"
            :disabled="signingOut"
            @click="handleLogout"
          >
            {{ signingOut ? 'در حال خروج…' : 'خروج از حساب' }}
          </button>
        </div>
      </header>

      <main class="content">
        <header class="page-head">
          <p v-if="eyebrow" class="eyebrow">{{ eyebrow }}</p>
          <h1>{{ title }}</h1>
          <p v-if="subtitle" class="subtitle">{{ subtitle }}</p>
        </header>
        <slot />
      </main>
    </div>
  </div>
</template>

<style scoped>
.owner-shell {
  display: grid;
  grid-template-columns: 17.5rem minmax(0, 1fr);
  min-height: 100vh;
  background: var(--color-bg);
}

.sidebar {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  height: 100vh;
  padding: var(--space-6) var(--space-4);
  color: #f9eef3;
  background:
    radial-gradient(circle at 85% 0%, rgb(255 255 255 / 14%) 0, transparent 42%),
    linear-gradient(180deg, #3a1423 0%, #582138 52%, #7c2f48 100%);
  overflow-y: auto;
}

.sidebar-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: var(--space-3);
  color: #fff;
  text-decoration: none;
  white-space: nowrap;
}

.brand-mark {
  display: grid;
  width: 2.4rem;
  height: 2.4rem;
  place-items: center;
  color: #5c2136;
  background: linear-gradient(135deg, #f6d7e2, #e9b3c6);
  border-radius: 0.8rem;
  font-weight: 900;
}

.brand-name {
  font-size: var(--text-base);
  font-weight: 800;
  letter-spacing: 0.04em;
}

.sidebar-close {
  display: none;
  padding: 0.35rem;
  color: #f9eef3;
  background: rgb(255 255 255 / 10%);
  border: 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.sidebar-close svg {
  width: 1.1rem;
  height: 1.1rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 2;
}

.nav {
  display: grid;
  gap: var(--space-1);
}

.nav-heading {
  margin: 0 0 var(--space-2);
  padding-inline: var(--space-3);
  color: rgb(249 238 243 / 55%);
  font-size: var(--text-xs);
  font-weight: 700;
}

.nav-heading--spaced {
  margin-top: var(--space-4);
}

.nav-link {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 0.7rem var(--space-3);
  color: rgb(249 238 243 / 80%);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition:
    background 140ms ease,
    color 140ms ease;
}

.nav-link svg {
  flex: 0 0 auto;
  width: 1.15rem;
  height: 1.15rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.nav-link:hover {
  color: #fff;
  background: rgb(255 255 255 / 10%);
}

.nav-link--active {
  color: #4a1a2c;
  background: linear-gradient(135deg, #f8dfe8, #eec2d2);
  box-shadow: 0 8px 18px rgb(0 0 0 / 18%);
}

.nav-link--active:hover {
  color: #4a1a2c;
  background: linear-gradient(135deg, #f8dfe8, #eec2d2);
}

.sidebar-footer {
  margin-top: auto;
  padding-top: var(--space-3);
  border-top: 1px solid rgb(255 255 255 / 14%);
}

.sidebar-logout {
  width: 100%;
  min-height: 2.5rem;
  padding: 0.5rem var(--space-3);
  color: #f9eef3;
  background: rgb(255 255 255 / 10%);
  border: 1px solid rgb(255 255 255 / 18%);
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.sidebar-logout:hover:not(:disabled) {
  background: rgb(255 255 255 / 18%);
}

.shell-main {
  min-width: 0;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) clamp(1.25rem, 3vw, 2.5rem);
  background: rgb(255 255 255 / 80%);
  border-bottom: 1px solid var(--color-border);
}

.breadcrumb {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.breadcrumb a {
  color: var(--color-text-muted);
  text-decoration: none;
  font-weight: 600;
}

.breadcrumb a:hover {
  color: var(--color-primary-strong);
}

.breadcrumb [aria-current='page'] {
  color: var(--color-text);
  font-weight: 700;
}

.topbar-user {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.user-link {
  color: var(--color-text);
  font-size: var(--text-sm);
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
}

.user-link:hover {
  color: var(--color-primary-strong);
}

.logout-inline {
  padding: 0.4rem 0.85rem;
  color: var(--color-primary-strong);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.logout-inline:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.logout-inline:disabled {
  opacity: 0.65;
  cursor: wait;
}

.logout-inline--compact {
  margin-inline-start: auto;
}

.mobile-bar {
  display: none;
  position: sticky;
  top: 0;
  z-index: 20;
  align-items: center;
  gap: var(--space-3);
  padding: 0.65rem var(--space-4);
  background: rgb(255 255 255 / 94%);
  border-bottom: 1px solid var(--color-border);
  backdrop-filter: blur(10px);
}

.menu-button {
  display: grid;
  width: 2.3rem;
  height: 2.3rem;
  place-items: center;
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border: 0;
  border-radius: var(--radius-md);
  cursor: pointer;
}

.menu-button svg {
  width: 1.15rem;
  height: 1.15rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 2;
}

.mobile-brand {
  font-weight: 800;
  letter-spacing: 0.04em;
}

.content {
  width: min(100%, 82rem);
  margin-inline: auto;
  padding: clamp(1.25rem, 3vw, 2.5rem);
}

.page-head {
  margin-bottom: var(--space-5);
}

.eyebrow {
  margin: 0 0 var(--space-1);
  color: var(--color-primary);
  font-size: var(--text-sm);
  font-weight: 700;
}

.page-head h1 {
  margin: 0 0 var(--space-2);
  font-size: clamp(1.5rem, 2.6vw, 2rem);
  text-wrap: balance;
}

.subtitle {
  max-width: 70ch;
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  line-height: 1.9;
}

.overlay {
  position: fixed;
  inset: 0;
  z-index: 30;
  background: rgb(30 10 20 / 45%);
  backdrop-filter: blur(2px);
}

@media (max-width: 1023px) {
  .owner-shell {
    grid-template-columns: minmax(0, 1fr);
  }

  .topbar {
    display: none;
  }

  .mobile-bar {
    display: flex;
  }

  .sidebar {
    position: fixed;
    top: 0;
    bottom: 0;
    inset-inline-start: 0;
    z-index: 40;
    width: min(18rem, 82vw);
    height: auto;
    transform: translateX(105%);
    transition: transform 200ms ease;
  }

  .sidebar--open {
    transform: translateX(0);
  }

  .sidebar-close {
    display: grid;
    place-items: center;
  }
}

@media (max-width: 640px) {
  .content {
    padding-inline: var(--space-4);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sidebar {
    transition: none;
  }
}
</style>
