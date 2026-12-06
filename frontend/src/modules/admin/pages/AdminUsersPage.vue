<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AdminLayout from '@/modules/admin/components/AdminLayout.vue'
import { roleLabels, statusLabel } from '@/modules/auth/labels'
import { adminApi, DEFAULT_PAGE_SIZE, type AdminUser } from '@/services/api/admin'
import { ApiError } from '@/services/api/client'

type FilterKey = 'all' | 'admin' | 'salon_owner' | 'customer' | 'pending_approval'
type ToastKind = 'success' | 'error'

interface ToastMessage {
  id: number
  kind: ToastKind
  text: string
}

const users = ref<AdminUser[]>([])
const nextCursor = ref<string | null>(null)
const loading = ref(false)
const loadingMore = ref(false)
const exporting = ref(false)
const exportError = ref('')
const failed = ref(false)
const errorText = ref('')
const loaded = ref(false)
const searchQuery = ref('')
const activeFilter = ref<FilterKey>('all')
const selectedUser = ref<AdminUser | null>(null)

/** The server caps a page at 100, so the export walks the cursor with that page size. */
const EXPORT_PAGE_SIZE = 100

const toasts = ref<ToastMessage[]>([])
let nextToastId = 1
const toastTimers = new Map<number, ReturnType<typeof setTimeout>>()

const FILTER_TABS: readonly { key: FilterKey; label: string }[] = [
  { key: 'all', label: 'همه' },
  { key: 'admin', label: 'مدیران' },
  { key: 'salon_owner', label: 'سالن‌داران' },
  { key: 'customer', label: 'مشتریان' },
  { key: 'pending_approval', label: 'در انتظار تأیید' },
]

const isEmpty = computed(() => loaded.value && users.value.length === 0)

const filteredUsers = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  return users.value.filter((user) => {
    if (activeFilter.value === 'pending_approval' && user.status !== 'pending_approval') {
      return false
    }
    if (
      activeFilter.value === 'admin' ||
      activeFilter.value === 'salon_owner' ||
      activeFilter.value === 'customer'
    ) {
      if (!user.roles.includes(activeFilter.value)) {
        return false
      }
    }
    if (!query) {
      return true
    }
    return (
      user.full_name.toLowerCase().includes(query) ||
      user.email.toLowerCase().includes(query) ||
      (user.phone ? user.phone.toLowerCase().includes(query) : false)
    )
  })
})

const hasActiveFilters = computed(
  () => activeFilter.value !== 'all' || searchQuery.value.trim().length > 0,
)

const numberFormatter = new Intl.NumberFormat('fa-IR')
const dateFormatter = new Intl.DateTimeFormat('fa-IR', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function formatDate(value: string): string {
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : dateFormatter.format(parsed)
}

function userInitial(name: string): string {
  const trimmed = name.trim()
  return trimmed ? trimmed.charAt(0) : 'ک'
}

function statusToneClass(status: string): string {
  switch (status) {
    case 'active':
      return 'status-label--active'
    case 'pending_approval':
      return 'status-label--pending'
    case 'rejected':
    case 'suspended':
      return 'status-label--danger'
    default:
      return ''
  }
}

function pushToast(kind: ToastKind, text: string): void {
  const id = nextToastId++
  toasts.value = [...toasts.value.slice(-3), { id, kind, text }]
  const timer = setTimeout(() => dismissToast(id), 4000)
  toastTimers.set(id, timer)
}

function dismissToast(id: number): void {
  const timer = toastTimers.get(id)
  if (timer) {
    clearTimeout(timer)
    toastTimers.delete(id)
  }
  toasts.value = toasts.value.filter((item) => item.id !== id)
}

function openDrawer(user: AdminUser): void {
  selectedUser.value = user
}

function closeDrawer(): void {
  selectedUser.value = null
}

async function copyField(value: string, label: string): Promise<void> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value)
    }
    pushToast('success', `${label} با موفقیت کپی شد.`)
  } catch {
    pushToast('error', `امکان کپی ${label} وجود نداشت.`)
  }
}

function clearFilters(): void {
  searchQuery.value = ''
  activeFilter.value = 'all'
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'FORBIDDEN') {
      return 'دسترسی به فهرست کاربران فقط برای مدیران مجاز است.'
    }
    if (error.code === 'UNAUTHENTICATED') {
      return 'نشست شما معتبر نیست. دوباره وارد شوید.'
    }
    return 'دریافت فهرست کاربران ناموفق بود. دوباره تلاش کنید.'
  }
  return 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
}

async function load(notifySuccess = false): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    const page = await adminApi.listUsers({ limit: DEFAULT_PAGE_SIZE })
    users.value = page.items
    nextCursor.value = page.next_cursor
    loaded.value = true
    if (selectedUser.value) {
      selectedUser.value = page.items.find((u) => u.id === selectedUser.value?.id) ?? null
    }
    if (notifySuccess) {
      pushToast('success', 'فهرست کاربران با موفقیت به‌روزرسانی شد.')
    }
  } catch (error) {
    failed.value = true
    errorText.value = errorMessage(error)
    pushToast('error', errorText.value)
  } finally {
    loading.value = false
  }
}

function csvCell(value: string): string {
  return `"${value.replaceAll('"', '""')}"`
}

/** Fetch every page, so the file is not limited to the rows already on screen. */
async function collectAllUsers(): Promise<AdminUser[]> {
  const collected: AdminUser[] = []
  let cursor: string | null = null
  do {
    const page: Awaited<ReturnType<typeof adminApi.listUsers>> = await adminApi.listUsers({
      limit: EXPORT_PAGE_SIZE,
      cursor,
    })
    collected.push(...page.items)
    cursor = page.next_cursor
  } while (cursor)
  return collected
}

function downloadCsv(rows: AdminUser[]): void {
  const header = ['نام', 'ایمیل', 'شماره تماس', 'نقش‌ها', 'وضعیت', 'تاریخ عضویت']
  const lines = [header.map(csvCell).join(',')]
  for (const user of rows) {
    lines.push(
      [
        user.full_name,
        user.email,
        user.phone ?? '',
        roleLabels(user.roles),
        statusLabel(user.status),
        user.created_at,
      ]
        .map(csvCell)
        .join(','),
    )
  }

  // The UTF-8 BOM keeps Persian headers readable when Excel opens the file.
  const blob = new Blob([`\uFEFF${lines.join('\r\n')}\r\n`], {
    type: 'text/csv;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `beautybook-users-${new Date().toISOString().slice(0, 10)}.csv`
  document.body.append(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

async function exportCsv(): Promise<void> {
  if (exporting.value) {
    return
  }
  exporting.value = true
  exportError.value = ''
  try {
    downloadCsv(await collectAllUsers())
    pushToast('success', 'خروجی CSV آماده شد.')
  } catch (error) {
    exportError.value = errorMessage(error)
    pushToast('error', exportError.value)
  } finally {
    exporting.value = false
  }
}

async function loadMore(): Promise<void> {
  if (!nextCursor.value || loadingMore.value) {
    return
  }
  loadingMore.value = true
  failed.value = false
  try {
    const page = await adminApi.listUsers({
      limit: DEFAULT_PAGE_SIZE,
      cursor: nextCursor.value,
    })
    users.value = [...users.value, ...page.items]
    nextCursor.value = page.next_cursor
    pushToast('success', `${numberFormatter.format(page.items.length)} کاربر جدید بارگذاری شد.`)
  } catch (error) {
    failed.value = true
    errorText.value = errorMessage(error)
    pushToast('error', errorText.value)
  } finally {
    loadingMore.value = false
  }
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && selectedUser.value) {
    closeDrawer()
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
  void load()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
  for (const timer of toastTimers.values()) {
    clearTimeout(timer)
  }
  toastTimers.clear()
})
</script>

<template>
  <AdminLayout
    eyebrow="پنل مدیریت"
    title="مدیریت کاربران"
    subtitle="همهٔ حساب‌های ثبت‌شده، همراه با نقش‌ها و وضعیتشان. برای مشاهدهٔ جزئیات کامل روی هر ردیف کلیک کنید."
  >
    <section class="card" aria-live="polite">
      <div v-if="loading" class="skeleton-table" role="status" aria-busy="true">
        <p class="visually-hidden">در حال دریافت فهرست کاربران…</p>
        <div v-for="row in 5" :key="row" class="skeleton-row" aria-hidden="true">
          <span class="skeleton-cell skeleton-w20"></span>
          <span class="skeleton-cell skeleton-w30"></span>
          <span class="skeleton-cell skeleton-w15"></span>
          <span class="skeleton-cell skeleton-w15"></span>
          <span class="skeleton-cell skeleton-w20"></span>
        </div>
      </div>

      <div v-else-if="failed" class="alert" role="alert">
        <p>{{ errorText }}</p>
        <button class="retry" type="button" @click="load()">تلاش دوباره</button>
      </div>

      <p v-else-if="isEmpty" class="state">هنوز هیچ کاربری ثبت نشده است.</p>

      <template v-else>
        <div class="toolbar">
          <div class="filter-tabs" role="tablist" aria-label="فیلتر کاربران">
            <button
              v-for="tab in FILTER_TABS"
              :key="tab.key"
              type="button"
              role="tab"
              class="filter-tab"
              :class="{ 'filter-tab--active': activeFilter === tab.key }"
              :aria-selected="activeFilter === tab.key"
              @click="activeFilter = tab.key"
            >
              {{ tab.label }}
            </button>
          </div>

          <div class="toolbar-actions">
            <input
              v-model="searchQuery"
              type="search"
              class="search-input"
              placeholder="جستجو با نام، ایمیل یا تلفن…"
              aria-label="جستجو در کاربران"
            />
            <button class="refresh-btn" type="button" :disabled="loading" @click="load(true)">
              به‌روزرسانی
            </button>
            <button class="export" type="button" :disabled="exporting" @click="exportCsv">
              {{ exporting ? 'در حال آماده‌سازی…' : 'خروجی CSV' }}
            </button>
          </div>
        </div>

        <p v-if="exportError" class="export-error" role="alert">{{ exportError }}</p>

        <p class="count">
          <template v-if="hasActiveFilters">
            {{ filteredUsers.length }} از {{ users.length }} کاربر نمایش داده شد.
          </template>
          <template v-else>{{ users.length }} کاربر نمایش داده شد.</template>
        </p>

        <div v-if="filteredUsers.length === 0" class="empty-filter">
          <p>هیچ کاربری با فیلتر فعلی پیدا نشد.</p>
          <button class="clear-btn" type="button" @click="clearFilters">پاک کردن فیلترها</button>
        </div>

        <div v-else class="table-shell">
          <div class="table-scroll">
            <table>
              <caption class="visually-hidden">
                فهرست کاربران بیوتی‌بوک
              </caption>
              <thead>
                <tr>
                  <th scope="col">نام</th>
                  <th scope="col">ایمیل</th>
                  <th scope="col">شماره تماس</th>
                  <th scope="col">نقش‌ها</th>
                  <th scope="col">وضعیت</th>
                  <th scope="col">تاریخ عضویت</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="user in filteredUsers"
                  :key="user.id"
                  class="user-row"
                  :class="{ 'user-row--selected': selectedUser?.id === user.id }"
                  tabindex="0"
                  role="button"
                  :aria-label="`مشاهده جزئیات ${user.full_name}`"
                  @click="openDrawer(user)"
                  @keydown.enter="openDrawer(user)"
                  @keydown.space.prevent="openDrawer(user)"
                >
                  <td data-label="نام">
                    <div class="name-cell">
                      <span class="row-avatar" aria-hidden="true">{{ userInitial(user.full_name) }}</span>
                      <span class="row-name">{{ user.full_name }}</span>
                    </div>
                  </td>
                  <td data-label="ایمیل">
                    <span dir="ltr" class="email">{{ user.email }}</span>
                  </td>
                  <td data-label="شماره تماس">
                    <span v-if="user.phone" dir="ltr" class="phone">{{ user.phone }}</span>
                    <span v-else class="muted-text">—</span>
                  </td>
                  <td data-label="نقش‌ها">{{ roleLabels(user.roles) }}</td>
                  <td data-label="وضعیت">
                    <span class="status-label" :class="statusToneClass(user.status)">
                      <span class="status-dot" aria-hidden="true"></span>
                      {{ statusLabel(user.status) }}
                    </span>
                  </td>
                  <td class="tabular date-cell" data-label="تاریخ عضویت">
                    {{ formatDate(user.created_at) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-if="nextCursor" class="more">
          <button type="button" :disabled="loadingMore" @click="loadMore">
            {{ loadingMore ? 'در حال بارگذاری…' : 'نمایش کاربران بیشتر' }}
          </button>
        </div>
      </template>
    </section>

    <Transition name="drawer-fade">
      <div v-if="selectedUser" class="drawer-backdrop" @click.self="closeDrawer">
        <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-user-name">
          <header class="drawer-head">
            <div class="drawer-identity">
              <span class="drawer-avatar" aria-hidden="true">
                {{ userInitial(selectedUser.full_name) }}
              </span>
              <div>
                <p class="drawer-eyebrow">جزئیات حساب کاربری</p>
                <h2 id="drawer-user-name">{{ selectedUser.full_name }}</h2>
              </div>
            </div>
            <button
              type="button"
              class="drawer-close"
              aria-label="بستن جزئیات کاربر"
              @click="closeDrawer"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </header>

          <div class="drawer-body">
            <dl class="detail-list">
              <div class="detail-item">
                <dt>ایمیل</dt>
                <dd class="detail-inline">
                  <span dir="ltr" class="email">{{ selectedUser.email }}</span>
                  <button
                    type="button"
                    class="copy-btn"
                    @click="copyField(selectedUser.email, 'ایمیل')"
                  >
                    کپی
                  </button>
                </dd>
              </div>

              <div class="detail-item">
                <dt>شماره تماس</dt>
                <dd class="tabular">
                  <span v-if="selectedUser.phone" dir="ltr">{{ selectedUser.phone }}</span>
                  <span v-else class="muted-text">ثبت نشده</span>
                </dd>
              </div>

              <div class="detail-item">
                <dt>نقش‌ها</dt>
                <dd>{{ roleLabels(selectedUser.roles) }}</dd>
              </div>

              <div class="detail-item">
                <dt>وضعیت حساب</dt>
                <dd>
                  <span class="status-label" :class="statusToneClass(selectedUser.status)">
                    <span class="status-dot" aria-hidden="true"></span>
                    {{ statusLabel(selectedUser.status) }}
                  </span>
                </dd>
              </div>

              <div class="detail-item">
                <dt>تاریخ عضویت</dt>
                <dd class="tabular">{{ formatDate(selectedUser.created_at) }}</dd>
              </div>

              <div class="detail-item">
                <dt>شناسهٔ یکتا</dt>
                <dd class="detail-inline">
                  <span dir="ltr" class="mono-id">{{ selectedUser.id }}</span>
                  <button
                    type="button"
                    class="copy-btn"
                    @click="copyField(selectedUser.id, 'شناسه کاربر')"
                  >
                    کپی
                  </button>
                </dd>
              </div>
            </dl>
          </div>

          <footer class="drawer-foot">
            <button type="button" class="drawer-done" @click="closeDrawer">بستن پنجره</button>
          </footer>
        </aside>
      </div>
    </Transition>

    <div class="toast-region" aria-live="polite" aria-atomic="true">
      <TransitionGroup name="toast-slide" tag="div" class="toast-stack">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          class="toast"
          :class="`toast--${toast.kind}`"
          role="status"
        >
          <span class="toast-dot" aria-hidden="true"></span>
          <span class="toast-text">{{ toast.text }}</span>
          <button
            type="button"
            class="toast-close"
            aria-label="بستن اعلان"
            @click="dismissToast(toast.id)"
          >
            ×
          </button>
        </div>
      </TransitionGroup>
    </div>
  </AdminLayout>
</template>

<style scoped>
.card {
  padding: clamp(1rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: 0 12px 32px rgb(36 26 31 / 6%);
}

.state {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin: 0;
  padding: var(--space-5);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.filter-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.filter-tab {
  padding: 0.45rem 0.85rem;
  color: var(--color-text-muted);
  background: #fbf7f8;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background 140ms ease,
    border-color 140ms ease,
    color 140ms ease;
}

.filter-tab:hover {
  color: var(--color-text);
  border-color: #cfb6c0;
}

.filter-tab--active {
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border-color: #dba8bb;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex: 1 1 20rem;
  justify-content: flex-end;
}

.search-input {
  width: min(100%, 18rem);
  min-height: 2.4rem;
  padding: 0.45rem 0.8rem;
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  transition:
    border-color 140ms ease,
    box-shadow 140ms ease;
}

.search-input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgb(166 61 99 / 14%);
}

.refresh-btn,
.clear-btn,
.export {
  padding: 0.48rem 0.9rem;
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

.refresh-btn:hover:not(:disabled),
.clear-btn:hover,
.export:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.export:disabled {
  cursor: wait;
  opacity: 0.7;
}

.export-error {
  margin: 0 0 var(--space-3);
  padding: var(--space-3);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.alert {
  padding: var(--space-4);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
}

.alert p {
  margin: 0 0 var(--space-3);
  font-size: var(--text-sm);
  line-height: 1.8;
}

.retry,
.more button {
  padding: 0.6rem var(--space-4);
  color: #fff;
  background: var(--color-primary);
  border: 0;
  border-radius: var(--radius-md);
  font-family: inherit;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.retry:disabled,
.more button:disabled {
  cursor: wait;
  opacity: 0.7;
}

.count {
  margin: 0 0 var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.tabular {
  font-variant-numeric: tabular-nums;
}

.empty-filter {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-5);
  background: #fbf7f8;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
}

.empty-filter p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.table-shell {
  border: 1px solid #efe4e8;
  border-radius: var(--radius-md);
  background: #fff;
  box-shadow: 0 6px 20px rgb(36 26 31 / 4%);
  overflow: hidden;
}

.table-scroll {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
  text-align: start;
}

thead {
  background: #faf5f7;
}

th,
td {
  padding: 0.85rem var(--space-4);
  border-bottom: 1px solid #f1e7eb;
  text-align: start;
  vertical-align: middle;
}

th {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  font-weight: 800;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.user-row {
  cursor: pointer;
  transition: background 140ms ease;
}

.user-row:hover {
  background: #fdf6f9;
}

.user-row:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
  background: #fdf6f9;
}

.user-row--selected {
  background: #faebf1;
}

tbody tr:last-child td {
  border-bottom: 0;
}

.name-cell {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}

.row-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 2rem;
  height: 2rem;
  place-items: center;
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border-radius: 0.6rem;
  font-size: var(--text-xs);
  font-weight: 800;
}

.row-name {
  font-weight: 700;
  color: var(--color-text);
}

.email,
.phone {
  display: inline-block;
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: 0.82rem;
  color: #4f3d46;
  white-space: nowrap;
}

.date-cell {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  white-space: nowrap;
}

.status-label {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
}

.status-dot {
  width: 0.48rem;
  height: 0.48rem;
  border-radius: 50%;
  background: currentColor;
}

.status-label--active {
  color: var(--color-success);
}

.status-label--pending {
  color: #a16207;
}

.status-label--danger {
  color: var(--color-danger);
}

.more {
  display: flex;
  justify-content: center;
  margin-top: var(--space-4);
}

/* Drawer */
.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  justify-content: flex-end;
  background: rgb(26 12 18 / 42%);
  backdrop-filter: blur(3px);
}

.drawer {
  display: flex;
  flex-direction: column;
  width: min(100%, 27rem);
  height: 100%;
  background: var(--color-surface);
  border-inline-start: 1px solid var(--color-border);
  box-shadow: -12px 0 40px rgb(26 12 18 / 18%);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-5);
  border-bottom: 1px solid var(--color-border);
  background: #fcf8f9;
}

.drawer-identity {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.drawer-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 2.85rem;
  height: 2.85rem;
  place-items: center;
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border-radius: 0.85rem;
  font-size: var(--text-lg);
  font-weight: 800;
}

.drawer-eyebrow {
  margin: 0 0 0.15rem;
  color: var(--color-primary);
  font-size: var(--text-xs);
  font-weight: 700;
}

.drawer-head h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.drawer-close {
  display: grid;
  width: 2.2rem;
  height: 2.2rem;
  place-items: center;
  color: var(--color-text-muted);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.drawer-close:hover {
  color: var(--color-text);
  border-color: #cfb6c0;
}

.drawer-close svg {
  width: 1rem;
  height: 1rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 2;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-5);
}

.detail-list {
  display: grid;
  gap: var(--space-4);
  margin: 0;
}

.detail-item {
  display: grid;
  gap: 0.35rem;
  padding-bottom: var(--space-3);
  border-bottom: 1px solid #f2e8ec;
}

.detail-item:last-child {
  border-bottom: 0;
}

.detail-item dt {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  font-weight: 700;
}

.detail-item dd {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text);
}

.detail-inline {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.copy-btn {
  padding: 0.25rem 0.65rem;
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border: 0;
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
}

.copy-btn:hover {
  opacity: 0.88;
}

.muted-text {
  color: var(--color-text-muted);
  font-weight: 500;
}

.mono-id {
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  overflow-wrap: anywhere;
}

.drawer-foot {
  padding: var(--space-4) var(--space-5);
  border-top: 1px solid var(--color-border);
  background: #fcf8f9;
}

.drawer-done {
  width: 100%;
  min-height: 2.7rem;
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: 700;
  cursor: pointer;
}

.drawer-done:hover {
  border-color: var(--color-primary);
  color: var(--color-primary-strong);
}

/* Toast Notifications */
.toast-region {
  position: fixed;
  bottom: 1.5rem;
  inset-inline-end: 1.5rem;
  z-index: 60;
  width: min(calc(100vw - 2rem), 22rem);
  pointer-events: none;
}

.toast-stack {
  display: grid;
  gap: 0.6rem;
}

.toast {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.8rem 1rem;
  color: #fff;
  background: #241a1f;
  border-radius: var(--radius-md);
  box-shadow: 0 14px 32px rgb(20 10 15 / 26%);
  font-size: var(--text-xs);
  font-weight: 600;
  line-height: 1.7;
  pointer-events: auto;
}

.toast--success {
  border-inline-start: 4px solid #34d399;
}

.toast--error {
  background: #6f1d1b;
  border-inline-start: 4px solid #fca5a5;
}

.toast-dot {
  flex: 0 0 auto;
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 50%;
  background: currentColor;
}

.toast--success .toast-dot {
  color: #34d399;
}

.toast--error .toast-dot {
  color: #fca5a5;
}

.toast-text {
  flex: 1;
}

.toast-close {
  flex: 0 0 auto;
  padding: 0.1rem 0.4rem;
  color: rgb(255 255 255 / 75%);
  background: transparent;
  border: 0;
  font-size: 1.1rem;
  line-height: 1;
  cursor: pointer;
}

.toast-close:hover {
  color: #fff;
}

/* Transitions */
.drawer-fade-enter-active,
.drawer-fade-leave-active {
  transition: opacity 180ms ease;
}

.drawer-fade-enter-from,
.drawer-fade-leave-to {
  opacity: 0;
}

.toast-slide-enter-active,
.toast-slide-leave-active {
  transition:
    opacity 200ms ease,
    transform 200ms ease;
}

.toast-slide-enter-from,
.toast-slide-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

/* Skeleton */
.skeleton-table {
  display: grid;
  gap: var(--space-3);
  padding-block: var(--space-2);
}

.skeleton-row {
  display: flex;
  gap: var(--space-3);
  padding-block: var(--space-2);
  border-bottom: 1px solid var(--color-border);
}

.skeleton-row:last-child {
  border-bottom: 0;
}

.skeleton-cell {
  height: 1rem;
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, #f1e6ea 25%, #e7d9de 50%, #f1e6ea 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s ease-in-out infinite;
}

.skeleton-w15 {
  flex: 0 0 14%;
}

.skeleton-w20 {
  flex: 0 0 18%;
}

.skeleton-w30 {
  flex: 1 1 26%;
}

@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }

  100% {
    background-position: -200% 0;
  }
}

@media (max-width: 640px) {
  .toolbar-actions {
    width: 100%;
    justify-content: space-between;
  }

  .search-input {
    width: 100%;
  }

  .table-shell {
    border: 0;
    box-shadow: none;
  }

  thead {
    display: none;
  }

  table,
  tbody,
  tr,
  td {
    display: block;
    width: 100%;
  }

  tr {
    padding-block: var(--space-3);
    border-bottom: 1px solid var(--color-border);
  }

  tbody tr:last-child {
    border-bottom: 0;
  }

  td {
    padding: 0.25rem 0;
    border-bottom: 0;
  }

  td::before {
    content: attr(data-label) ': ';
    color: var(--color-text-muted);
    font-size: var(--text-xs);
  }

  .email,
  .phone {
    white-space: normal;
    overflow-wrap: anywhere;
  }
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

@media (prefers-reduced-motion: reduce) {
  .skeleton-cell,
  .drawer-fade-enter-active,
  .drawer-fade-leave-active,
  .toast-slide-enter-active,
  .toast-slide-leave-active {
    animation: none;
    transition: none;
  }
}
</style>
