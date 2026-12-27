<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { bookingStatusLabel } from '@/modules/auth/labels'
import OwnerLayout from '@/modules/owner-dashboard/components/OwnerLayout.vue'
import { ApiError } from '@/services/api/client'
import {
  ownerApi,
  type OwnerBookingItem,
  type OwnerDashboardResponse,
} from '@/services/api/owner'

type FilterStatus = 'all' | 'confirmed' | 'completed' | 'cancelled' | 'no_show'
type ToastKind = 'success' | 'error'

interface ToastMessage {
  id: number
  kind: ToastKind
  text: string
}

const dashboard = ref<OwnerDashboardResponse | null>(null)
const bookings = ref<OwnerBookingItem[]>([])
const loading = ref(false)
const failed = ref(false)
const errorText = ref('')
const activeFilter = ref<FilterStatus>('all')
const searchQuery = ref('')
const selectedBooking = ref<OwnerBookingItem | null>(null)
const updatingId = ref<string | null>(null)

const toasts = ref<ToastMessage[]>([])
let nextToastId = 1
const toastTimers = new Map<number, ReturnType<typeof setTimeout>>()

const FILTER_TABS: readonly { key: FilterStatus; label: string }[] = [
  { key: 'all', label: 'همه' },
  { key: 'confirmed', label: 'تأییدشده' },
  { key: 'completed', label: 'تکمیل‌شده' },
  { key: 'cancelled', label: 'لغوشده' },
  { key: 'no_show', label: 'عدم حضور' },
]

const numberFormatter = new Intl.NumberFormat('fa-IR')

function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

function formatPrice(minor: number): string {
  return `${numberFormatter.format(minor)} تومان`
}

function formatDateTime(iso: string, timeZone: string): string {
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return iso
  return new Intl.DateTimeFormat('fa-IR', {
    timeZone,
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(parsed)
}

function statusToneClass(status: string): string {
  switch (status) {
    case 'confirmed':
      return 'status-label--confirmed'
    case 'completed':
      return 'status-label--active'
    case 'cancelled_by_customer':
    case 'cancelled_by_owner':
    case 'no_show':
      return 'status-label--danger'
    default:
      return ''
  }
}

const kpiCards = computed(() => {
  const stats = dashboard.value?.stats
  return [
    {
      key: 'today',
      label: 'نوبت‌های امروز',
      value: formatNumber(stats?.today_bookings ?? 0),
      note: 'نوبت‌های برنامه‌ریزی‌شدهٔ امروز',
    },
    {
      key: 'upcoming',
      label: 'نوبت‌های پیشِ‌رو',
      value: formatNumber(stats?.upcoming_bookings ?? 0),
      note: 'رزروهای تأییدشدهٔ آینده',
    },
    {
      key: 'services',
      label: 'خدمات فعال سالن',
      value: formatNumber(stats?.active_services ?? 0),
      note: 'قابل انتخاب توسط مشتریان',
    },
    {
      key: 'revenue',
      label: 'برآورد درآمد نوبت‌ها',
      value: formatPrice(stats?.monthly_revenue_minor ?? 0),
      note: 'مجموع نوبت‌های تأیید و تکمیل‌شده',
    },
  ]
})

const filteredBookings = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return bookings.value.filter((b) => {
    if (activeFilter.value === 'cancelled') {
      if (b.status !== 'cancelled_by_customer' && b.status !== 'cancelled_by_owner') return false
    } else if (activeFilter.value !== 'all') {
      if (b.status !== activeFilter.value) return false
    }

    if (!q) return true
    return (
      b.customer.full_name.toLowerCase().includes(q) ||
      (b.customer.phone ? b.customer.phone.toLowerCase().includes(q) : false) ||
      b.service_name.toLowerCase().includes(q)
    )
  })
})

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
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'FORBIDDEN') {
      return 'دسترسی به پنل سالن‌دار فقط برای صاحبان سالن مجاز است.'
    }
    if (error.code === 'UNAUTHENTICATED') {
      return 'نشست شما معتبر نیست. دوباره وارد شوید.'
    }
    if (error.code === 'SALON_NOT_FOUND') {
      return 'هنوز سالنی برای این حساب ثبت نشده است.'
    }
    return 'دریافت اطلاعات داشبورد سالن ناموفق بود.'
  }
  return 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
}

async function load(notify = false): Promise<void> {
  loading.value = true
  failed.value = false
  errorText.value = ''
  try {
    const [dash, list] = await Promise.all([ownerApi.getDashboard(), ownerApi.listBookings('all')])
    dashboard.value = dash
    bookings.value = list.items
    if (selectedBooking.value) {
      selectedBooking.value = list.items.find((b) => b.id === selectedBooking.value?.id) ?? null
    }
    if (notify) {
      pushToast('success', 'نوبت‌ها و آمار سالن به‌روزرسانی شد.')
    }
  } catch (err) {
    failed.value = true
    errorText.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

async function changeStatus(
  booking: OwnerBookingItem,
  nextStatus: 'completed' | 'no_show' | 'cancelled_by_owner',
): Promise<void> {
  if (updatingId.value) return
  updatingId.value = booking.id
  try {
    const updated = await ownerApi.updateBookingStatus(booking.id, nextStatus)
    if (selectedBooking.value?.id === updated.id) {
      selectedBooking.value = updated
    }
    pushToast('success', `وضعیت نوبت به «${bookingStatusLabel(nextStatus)}» تغییر یافت.`)
    await load()
  } catch (err) {
    pushToast(
      'error',
      err instanceof ApiError ? 'به‌روزرسانی وضعیت نوبت ممکن نیست.' : 'ارتباط با سرور برقرار نشد.',
    )
  } finally {
    updatingId.value = null
  }
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && selectedBooking.value) {
    selectedBooking.value = null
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
  <OwnerLayout
    eyebrow="پنل سالن‌دار"
    :title="dashboard?.salon.name ? `داشبورد · ${dashboard.salon.name}` : 'نمای کلی و نوبت‌ها'"
    subtitle="مدیریت نوبت‌های مشتریان، پیگیری وضعیت روزانه و نظارت بر عملکرد سالن."
  >
    <div v-if="loading" class="skeleton-wrap" role="status" aria-busy="true">
      <p class="visually-hidden">در حال دریافت اطلاعات سالن…</p>
      <div class="stats-grid" aria-hidden="true">
        <div v-for="i in 4" :key="i" class="skeleton-card">
          <div class="skeleton-line skeleton-short"></div>
          <div class="skeleton-line skeleton-num"></div>
          <div class="skeleton-line skeleton-mid"></div>
        </div>
      </div>
      <div class="skeleton-table" aria-hidden="true">
        <div v-for="row in 4" :key="row" class="skeleton-row"></div>
      </div>
    </div>

    <div v-else-if="failed" class="alert" role="alert">
      <p>{{ errorText }}</p>
      <button class="primary-btn" type="button" @click="load()">تلاش دوباره</button>
    </div>

    <template v-else>
      <div v-if="dashboard && !dashboard.salon.is_published" class="notice-banner" role="status">
        <span>سالن شما در حال حاضر در حالت پیش‌نویس است و برای مشتریان نمایش داده نمی‌شود.</span>
        <RouterLink to="/owner/salon" class="banner-link">تنظیم و انتشار سالن</RouterLink>
      </div>

      <section class="stats-grid" aria-label="آمار سالن">
        <article v-for="card in kpiCards" :key="card.key" class="stat-card">
          <p class="stat-label">{{ card.label }}</p>
          <p class="stat-value tabular">{{ card.value }}</p>
          <p class="stat-note">{{ card.note }}</p>
        </article>
      </section>

      <section class="panel" aria-live="polite">
        <div class="toolbar">
          <div class="filter-tabs" role="tablist" aria-label="فیلتر وضعیت نوبت‌های سالن">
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
              placeholder="جستجو با نام مشتری، تلفن یا خدمت…"
              aria-label="جستجو در نوبت‌های سالن"
            />
            <button class="secondary-btn" type="button" @click="load(true)">به‌روزرسانی</button>
          </div>
        </div>

        <div v-if="bookings.length === 0" class="empty-state">
          <h2>هنوز نوبتی برای سالن ثبت نشده است</h2>
          <p>پس از ثبت اولین نوبت توسط مشتریان، لیست نوبت‌ها در اینجا نمایش داده می‌شود.</p>
          <RouterLink to="/owner/services" class="primary-btn">مدیریت خدمات سالن</RouterLink>
        </div>

        <div v-else-if="filteredBookings.length === 0" class="empty-state">
          <p>هیچ نوبتی با فیلتر انتخاب‌شده پیدا نشد.</p>
          <button
            class="secondary-btn"
            type="button"
            @click="
              activeFilter = 'all';
              searchQuery = ''
            "
          >
            پاک کردن فیلترها
          </button>
        </div>

        <div v-else class="table-shell">
          <div class="table-scroll">
            <table>
              <caption class="visually-hidden">فهرست نوبت‌های سالن</caption>
              <thead>
                <tr>
                  <th scope="col">مشتری</th>
                  <th scope="col">خدمت</th>
                  <th scope="col">زمان نوبت</th>
                  <th scope="col">مبلغ</th>
                  <th scope="col">وضعیت</th>
                  <th scope="col">مدیریت</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="booking in filteredBookings" :key="booking.id" class="booking-row">
                  <td data-label="مشتری">
                    <div class="customer-cell">
                      <strong>{{ booking.customer.full_name }}</strong>
                      <span dir="ltr" class="muted-sub tabular">
                        {{ booking.customer.phone || 'بدون شماره' }}
                      </span>
                    </div>
                  </td>
                  <td data-label="خدمت">
                    <span>{{ booking.service_name }}</span>
                    <span class="muted-sub tabular">
                      · {{ formatNumber(booking.duration_minutes) }} دقیقه
                    </span>
                  </td>
                  <td class="tabular" data-label="زمان نوبت">
                    {{ formatDateTime(booking.start_at, booking.salon_timezone) }}
                  </td>
                  <td class="tabular" data-label="مبلغ">
                    {{ formatPrice(booking.price_minor) }}
                  </td>
                  <td data-label="وضعیت">
                    <span class="status-label" :class="statusToneClass(booking.status)">
                      <span class="status-dot" aria-hidden="true"></span>
                      {{ bookingStatusLabel(booking.status) }}
                    </span>
                  </td>
                  <td data-label="مدیریت">
                    <div class="row-actions">
                      <button
                        type="button"
                        class="action-link"
                        @click="selectedBooking = booking"
                      >
                        جزئیات
                      </button>
                      <template v-if="booking.status === 'confirmed'">
                        <button
                          type="button"
                          class="action-link action-link--success"
                          :disabled="updatingId === booking.id"
                          @click="changeStatus(booking, 'completed')"
                        >
                          تکمیل
                        </button>
                        <button
                          type="button"
                          class="action-link"
                          :disabled="updatingId === booking.id"
                          @click="changeStatus(booking, 'no_show')"
                        >
                          عدم حضور
                        </button>
                        <button
                          type="button"
                          class="action-link action-link--danger"
                          :disabled="updatingId === booking.id"
                          @click="changeStatus(booking, 'cancelled_by_owner')"
                        >
                          لغو
                        </button>
                      </template>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </template>

    <div v-if="selectedBooking" class="modal-backdrop" @click.self="selectedBooking = null">
      <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="owner-booking-title">
        <header class="drawer-head">
          <div>
            <p class="drawer-eyebrow">جزئیات نوبت مشتری</p>
            <h2 id="owner-booking-title">{{ selectedBooking.customer.full_name }}</h2>
          </div>
          <button
            type="button"
            class="close-btn"
            aria-label="بستن جزئیات"
            @click="selectedBooking = null"
          >
            ×
          </button>
        </header>

        <div class="drawer-body">
          <dl class="detail-list">
            <div>
              <dt>خدمت</dt>
              <dd>{{ selectedBooking.service_name }}</dd>
            </div>
            <div>
              <dt>شماره تماس مشتری</dt>
              <dd dir="ltr" class="tabular">{{ selectedBooking.customer.phone || 'ثبت نشده' }}</dd>
            </div>
            <div>
              <dt>زمان نوبت</dt>
              <dd class="tabular">
                {{ formatDateTime(selectedBooking.start_at, selectedBooking.salon_timezone) }}
              </dd>
            </div>
            <div>
              <dt>مبلغ اسنپ‌شات</dt>
              <dd class="tabular">{{ formatPrice(selectedBooking.price_minor) }}</dd>
            </div>
            <div>
              <dt>وضعیت فعلی</dt>
              <dd>{{ bookingStatusLabel(selectedBooking.status) }}</dd>
            </div>
            <div v-if="selectedBooking.notes">
              <dt>یادداشت مشتری</dt>
              <dd>{{ selectedBooking.notes }}</dd>
            </div>
          </dl>

          <div v-if="selectedBooking.status === 'confirmed'" class="drawer-actions">
            <button
              type="button"
              class="primary-btn"
              :disabled="updatingId === selectedBooking.id"
              @click="changeStatus(selectedBooking, 'completed')"
            >
              تکمیل نوبت
            </button>
            <button
              type="button"
              class="secondary-btn"
              :disabled="updatingId === selectedBooking.id"
              @click="changeStatus(selectedBooking, 'no_show')"
            >
              ثبت عدم حضور
            </button>
            <button
              type="button"
              class="danger-btn"
              :disabled="updatingId === selectedBooking.id"
              @click="changeStatus(selectedBooking, 'cancelled_by_owner')"
            >
              لغو نوبت
            </button>
          </div>
        </div>
      </aside>
    </div>

    <div class="toast-region" aria-live="polite" aria-atomic="true">
      <div v-for="toast in toasts" :key="toast.id" class="toast" :class="`toast--${toast.kind}`">
        <span>{{ toast.text }}</span>
        <button type="button" class="toast-close" aria-label="بستن اعلان" @click="dismissToast(toast.id)">
          ×
        </button>
      </div>
    </div>
  </OwnerLayout>
</template>

<style scoped>
.notice-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  margin-bottom: var(--space-4);
  color: #78350f;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.banner-link {
  font-weight: 700;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
  margin-bottom: var(--space-4);
}

.stat-card {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.stat-label {
  margin: 0 0 var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  font-weight: 600;
}

.stat-value {
  margin: 0 0 var(--space-2);
  font-size: var(--text-2xl);
  font-weight: 800;
}

.stat-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.panel {
  padding: clamp(1rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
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
  gap: 0.35rem;
  padding: 0.25rem;
  background: #f8f1f3;
  border-radius: var(--radius-md);
}

.filter-tab {
  padding: 0.45rem 0.85rem;
  color: var(--color-text-muted);
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.filter-tab--active {
  color: var(--color-primary-strong);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.search-input {
  min-height: 2.5rem;
  padding: 0.45rem 0.85rem;
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
}

.primary-btn,
.secondary-btn,
.danger-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.5rem;
  padding: 0.5rem 1rem;
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
}

.primary-btn {
  color: #fff;
  background: var(--color-primary);
  border: 0;
}

.secondary-btn {
  color: var(--color-primary-strong);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
}

.danger-btn {
  color: #fff;
  background: var(--color-danger);
  border: 0;
}

.table-shell {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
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
  white-space: nowrap;
}

tbody tr:last-child td {
  border-bottom: 0;
}

.booking-row:hover {
  background: #fdf6f9;
}

.customer-cell {
  display: grid;
  gap: 0.15rem;
}

.muted-sub {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.tabular {
  font-variant-numeric: tabular-nums;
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

.status-label--confirmed {
  color: #1d4ed8;
}

.status-label--active {
  color: var(--color-success);
}

.status-label--danger {
  color: var(--color-danger);
}

.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.65rem;
}

.action-link {
  padding: 0.2rem 0.35rem;
  color: var(--color-primary-strong);
  background: transparent;
  border: 0;
  font-size: var(--text-xs);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.action-link--success {
  color: var(--color-success);
}

.action-link--danger {
  color: var(--color-danger);
}

.empty-state {
  display: grid;
  justify-items: start;
  gap: var(--space-3);
  padding: var(--space-6);
  background: #fbf7f8;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
}

.alert {
  padding: var(--space-4);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgb(26 12 18 / 45%);
  backdrop-filter: blur(3px);
}

.drawer {
  position: fixed;
  inset-block: 0;
  inset-inline-end: 0;
  display: flex;
  flex-direction: column;
  width: min(100%, 27rem);
  background: var(--color-surface);
  border-inline-start: 1px solid var(--color-border);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-4) var(--space-5);
  border-bottom: 1px solid var(--color-border);
  background: #fcf8f9;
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

.close-btn {
  width: 2.2rem;
  height: 2.2rem;
  color: var(--color-text-muted);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 1.25rem;
  cursor: pointer;
}

.drawer-body {
  display: grid;
  gap: var(--space-5);
  padding: var(--space-5);
}

.detail-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
}

.detail-list > div {
  display: grid;
  gap: 0.25rem;
  padding-bottom: var(--space-3);
  border-bottom: 1px solid #f2e8ec;
}

.detail-list dt {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  font-weight: 700;
}

.detail-list dd {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
}

.drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.toast-region {
  position: fixed;
  bottom: 1.5rem;
  inset-inline-end: 1.5rem;
  z-index: 60;
  display: grid;
  gap: 0.5rem;
}

.toast {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  color: #fff;
  background: #241a1f;
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  font-weight: 600;
}

.toast--error {
  background: #7f1d1d;
}

.toast-close {
  color: #fff;
  background: transparent;
  border: 0;
  font-size: 1.1rem;
  cursor: pointer;
}

.skeleton-wrap {
  display: grid;
  gap: var(--space-4);
}

.skeleton-card,
.skeleton-table {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.skeleton-line {
  border-radius: var(--radius-sm);
  background: #f1e6ea;
}

.skeleton-short {
  width: 55%;
  height: 0.9rem;
  margin-bottom: var(--space-3);
}

.skeleton-num {
  width: 40%;
  height: 1.8rem;
  margin-bottom: var(--space-3);
}

.skeleton-mid {
  width: 75%;
  height: 0.75rem;
}

.skeleton-row {
  height: 2.5rem;
  margin-bottom: var(--space-3);
  border-radius: var(--radius-sm);
  background: #f1e6ea;
}

@media (max-width: 1100px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .stats-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .table-shell {
    border: 0;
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

  td {
    padding: 0.3rem 0;
    border-bottom: 0;
  }

  td::before {
    content: attr(data-label) ': ';
    color: var(--color-text-muted);
    font-size: var(--text-xs);
  }
}
</style>
