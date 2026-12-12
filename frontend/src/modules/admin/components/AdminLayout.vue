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

watch(
  () => route.fullPath,
  () => {
    sidebarOpen.value = false
  },
)

const NAV = [
  { to: '/admin', label: 'داشبورد', icon: 'grid' },
  { to: '/admin/users', label: 'مدیریت کاربران', icon: 'users' },
  { to: '/admin/salons', label: 'مدیریت سالن‌ها', icon: 'store' },
  { to: '/admin/settings', label: 'تنظیمات', icon: 'sliders' },
  { to: '/admin/profile', label: 'پروفایل', icon: 'user' },
] as const

const ICONS: Record<string, string> = {
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z',
  users:
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  store: 'M3 9l1.5-5h15L21 9M4 9v11h16V9M9 20v-6h6v6',
  sliders: 'M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
}

function isActive(path: string): boolean {
  return path === '/admin' ? route.path === '/admin' : route.path.startsWith(path)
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
  <div class="admin-shell">
    <div v-if="sidebarOpen" class="overlay" @click="sidebarOpen = false"></div>

    <aside
      id="admin-sidebar"
      class="sidebar"
      :class="{ 'sidebar--open': sidebarOpen }"
      aria-label="منوی مدیریت"
    >
      <div class="sidebar-top">
        <RouterLink class="brand" to="/admin">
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

      <nav class="nav" aria-label="بخش‌های پنل مدیریت">
        <p class="nav-heading">مدیریت</p>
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
      </nav>

      <div class="sidebar-footer">
        <RouterLink class="back-link" to="/">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          بازگشت به سایت
        </RouterLink>
      </div>
    </aside>

    <div class="admin-main">
      <header class="mobile-bar">
        <button
          class="menu-button"
          type="button"
          aria-controls="admin-sidebar"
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

      <header class="topbar" aria-label="نوار بالای مدیریت">
        <nav class="breadcrumb" aria-label="مسیر صفحه">
          <RouterLink to="/admin">پنل مدیریت</RouterLink>
          <span class="sep" aria-hidden="true">/</span>
          <span aria-current="page">{{ props.title }}</span>
        </nav>

        <div v-if="currentUser" class="topbar-user">
          <RouterLink class="user-link" to="/admin/profile">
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
.admin-shell {
  display: grid;
  grid-template-columns: 17.5rem minmax(0, 1fr);
  min-height: 100vh;
  background: #f7f1f3;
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
  letter-spacing: 0.08em;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 0.7rem var(--space-3);
  color: rgb(249 238 243 / 78%);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: 600;
  text-decoration: none;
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
}

.back-link {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3);
  color: rgb(249 238 243 / 70%);
  border-top: 1px solid rgb(255 255 255 / 12%);
  font-size: var(--text-sm);
  text-decoration: none;
}

.back-link svg {
  width: 1rem;
  height: 1rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.back-link:hover {
  color: #fff;
}

.admin-main {
  min-width: 0;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) clamp(1.25rem, 3vw, 2.5rem);
  background: rgb(255 255 255 / 72%);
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

.breadcrumb .sep {
  opacity: 0.55;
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
  transition:
    border-color 140ms ease,
    background 140ms ease;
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
  background: rgb(255 255 255 / 92%);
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
  .admin-shell {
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
    transition: transform 220ms ease;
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
