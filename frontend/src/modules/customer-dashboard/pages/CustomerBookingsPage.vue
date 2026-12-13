<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

import { bookingStatusLabel } from '@/modules/auth/labels'
import CustomerLayout from '@/modules/customer-dashboard/components/CustomerLayout.vue'
import { ApiError } from '@/services/api/client'
import {
  customerApi,
  type AvailableSlot,
  type BookingItem,
  type CustomerBookingStats,
  type PublicSalonSummary,
} from '@/services/api/customer'

type ScopeTab = 'all' | 'upcoming' | 'past' | 'cancelled'
type ToastKind = 'success' | 'error'

interface ToastMessage {
  id: number
  kind: ToastKind
  text: string
}

const bookings = ref<BookingItem[]>([])
const stats = ref<CustomerBookingStats>({
  upcoming_count: 0,
  completed_count: 0,
  cancelled_count: 0,
  total_spent_minor: 0,
})
const loading = ref(false)
const failed = ref(false)
const errorText = ref('')
const activeTab = ref<ScopeTab>('all')
const searchQuery = ref('')

const selectedBooking = ref<BookingItem | null>(null)
const cancellingId = ref<string | null>(null)
const cancelReason = ref('')
const cancelModalBooking = ref<BookingItem | null>(null)

// New booking modal state
const newBookingOpen = ref(false)
const salons = ref<PublicSalonSummary[]>([])
const loadingSalons = ref(false)
const bookingForm = reactive({
  salonId: '',
  serviceId: '',
  date: defaultTomorrowDate(),
  startAt: '',
  notes: '',
})
const availableSlots = ref<AvailableSlot[]>([])
const loadingSlots = ref(false)
const submittingBooking = ref(false)
const bookingError = ref('')
let currentIdempotencyKey = generateKey()

// Reschedule modal state
const rescheduleBooking = ref<BookingItem | null>(null)
const rescheduleDate = ref(defaultTomorrowDate())
const rescheduleSlots = ref<AvailableSlot[]>([])
const rescheduleStartAt = ref('')
const loadingRescheduleSlots = ref(false)
const submittingReschedule = ref(false)
const rescheduleError = ref('')

const toasts = ref<ToastMessage[]>([])
let nextToastId = 1
const toastTimers = new Map<number, ReturnType<typeof setTimeout>>()

const FILTER_TABS: readonly { key: ScopeTab; label: string }[] = [
  { key: 'all', label: 'همه' },
  { key: 'upcoming', label: 'پیشِ‌رو' },
  { key: 'past', label: 'گذشته' },
  { key: 'cancelled', label: 'لغوشده' },
]

const numberFormatter = new Intl.NumberFormat('fa-IR')

function generateKey(): string {
  return typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `bk-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function defaultTomorrowDate(): string {
  const dt = new Date(Date.now() + 24 * 60 * 60 * 1000)
  return dt.toISOString().slice(0, 10)
}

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

const kpiCards = computed(() => [
  {
    key: 'upcoming',
    label: 'نوبت‌های پیشِ‌رو',
    value: formatNumber(stats.value.upcoming_count),
    note: 'نوبت‌های تأییدشدهٔ آینده',
  },
  {
    key: 'completed',
    label: 'نوبت‌های تکمیل‌شده',
    value: formatNumber(stats.value.completed_count),
    note: 'خدمات انجام‌شده تا امروز',
  },
  {
    key: 'cancelled',
    label: 'نوبت‌های لغوشده',
    value: formatNumber(stats.value.cancelled_count),
    note: 'توسط شما یا سالن',
  },
  {
    key: 'spent',
    label: 'مجموع هزینهٔ تکمیل‌شده',
    value: formatPrice(stats.value.total_spent_minor),
    note: 'محاسبه با واحد صحیح تومان',
  },
])

const filteredBookings = computed(() => {
  const nowMs = Date.now()
  const q = searchQuery.value.trim().toLowerCase()
  return bookings.value.filter((item) => {
    if (activeTab.value === 'upcoming') {
      if (!(item.status === 'confirmed' && Date.parse(item.start_at) >= nowMs)) return false
    } else if (activeTab.value === 'past') {
      if (
        !(
          item.status === 'completed' ||
          item.status === 'no_show' ||
          (item.status === 'confirmed' && Date.parse(item.start_at) < nowMs)
        )
      ) {
        return false
      }
    } else if (activeTab.value === 'cancelled') {
      if (item.status !== 'cancelled_by_customer' && item.status !== 'cancelled_by_owner') {
        return false
      }
    }

    if (!q) return true
    return (
      item.salon_name.toLowerCase().includes(q) ||
      item.service_name.toLowerCase().includes(q)
    )
  })
})

const selectedSalon = computed(
  () => salons.value.find((s) => s.id === bookingForm.salonId) ?? null,
)
const selectedSalonServices = computed(() => selectedSalon.value?.services ?? [])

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

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.code === 'UNAUTHENTICATED') {
      return 'نشست شما معتبر نیست. دوباره وارد شوید.'
    }
    if (error.code === 'FORBIDDEN') {
      return 'شما اجازهٔ انجام این عملیات را ندارید.'
    }
    if (error.code === 'SLOT_UNAVAILABLE') {
      return 'این بازهٔ زمانی دیگر خالی نیست. ساعت دیگری را انتخاب کنید.'
    }
    if (error.code === 'INVALID_STATE_TRANSITION') {
      return 'تغییر وضعیت برای این نوبت امکان‌پذیر نیست.'
    }
    return fallback
  }
  return 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
}

async function loadBookings(notify = false): Promise<void> {
  loading.value = true
  failed.value = false
  errorText.value = ''
  try {
    const res = await customerApi.listBookings('all')
    bookings.value = res.items
    stats.value = res.stats
    if (selectedBooking.value) {
      selectedBooking.value = res.items.find((b) => b.id === selectedBooking.value?.id) ?? null
    }
    if (notify) {
      pushToast('success', 'فهرست نوبت‌ها به‌روزرسانی شد.')
    }
  } catch (err) {
    failed.value = true
    errorText.value = errorMessage(err, 'دریافت فهرست نوبت‌ها ناموفق بود.')
  } finally {
    loading.value = false
  }
}

async function openNewBookingModal(): Promise<void> {
  newBookingOpen.value = true
  bookingError.value = ''
  bookingForm.startAt = ''
  bookingForm.notes = ''
  currentIdempotencyKey = generateKey()

  if (salons.value.length === 0) {
    loadingSalons.value = true
    try {
      const res = await customerApi.listSalons()
      salons.value = res.items
    } catch (err) {
      bookingError.value = errorMessage(err, 'دریافت فهرست سالن‌ها ناموفق بود.')
    } finally {
      loadingSalons.value = false
    }
  }

  const firstSalon = salons.value[0]
  if (firstSalon && !bookingForm.salonId) {
    bookingForm.salonId = firstSalon.id
    bookingForm.serviceId = firstSalon.services[0]?.id ?? ''
  }
  await fetchNewBookingSlots()
}

async function fetchNewBookingSlots(): Promise<void> {
  const salon = selectedSalon.value
  if (!salon || !bookingForm.serviceId || !bookingForm.date) {
    availableSlots.value = []
    bookingForm.startAt = ''
    return
  }
  loadingSlots.value = true
  bookingForm.startAt = ''
  try {
    const res = await customerApi.getAvailability(salon.slug, bookingForm.serviceId, bookingForm.date)
    availableSlots.value = res.slots
    if (res.slots[0]) {
      bookingForm.startAt = res.slots[0].start_at
    }
  } catch (err) {
    availableSlots.value = []
    bookingError.value = errorMessage(err, 'دریافت ساعت‌های آزاد ناموفق بود.')
  } finally {
    loadingSlots.value = false
  }
}

watch(
  () => bookingForm.salonId,
  () => {
    const firstSvc = selectedSalonServices.value[0]?.id ?? ''
    if (!selectedSalonServices.value.some((s) => s.id === bookingForm.serviceId)) {
      bookingForm.serviceId = firstSvc
    }
    if (newBookingOpen.value) {
      void fetchNewBookingSlots()
    }
  },
)

watch(
  () => [bookingForm.serviceId, bookingForm.date],
  () => {
    if (newBookingOpen.value) {
      void fetchNewBookingSlots()
    }
  },
)

async function submitNewBooking(): Promise<void> {
  if (!bookingForm.salonId || !bookingForm.serviceId || !bookingForm.startAt) {
    bookingError.value = 'لطفاً سالن، خدمت و ساعت نوبت را انتخاب کنید.'
    return
  }
  submittingBooking.value = true
  bookingError.value = ''
  try {
    await customerApi.createBooking(
      {
        salon_id: bookingForm.salonId,
        service_id: bookingForm.serviceId,
        start_at: bookingForm.startAt,
        ...(bookingForm.notes.trim() ? { notes: bookingForm.notes.trim() } : {}),
      },
      currentIdempotencyKey,
    )
    newBookingOpen.value = false
    pushToast('success', 'نوبت جدید شما با موفقیت ثبت شد.')
    await loadBookings()
  } catch (err) {
    bookingError.value = errorMessage(err, 'ثبت نوبت ناموفق بود.')
    if (err instanceof ApiError && err.code === 'SLOT_UNAVAILABLE') {
      currentIdempotencyKey = generateKey()
      await fetchNewBookingSlots()
    }
  } finally {
    submittingBooking.value = false
  }
}

function openCancelConfirm(booking: BookingItem): void {
  cancelModalBooking.value = booking
  cancelReason.value = ''
}

async function confirmCancel(): Promise<void> {
  const target = cancelModalBooking.value
  if (!target || cancellingId.value) return
  cancellingId.value = target.id
  try {
    const updated = await customerApi.cancelBooking(target.id, cancelReason.value.trim() || undefined)
    cancelModalBooking.value = null
    if (selectedBooking.value?.id === updated.id) {
      selectedBooking.value = updated
    }
    pushToast('success', 'نوبت با موفقیت لغو شد.')
    await loadBookings()
  } catch (err) {
    pushToast('error', errorMessage(err, 'لغو نوبت ناموفق بود.'))
  } finally {
    cancellingId.value = null
  }
}

async function openReschedule(booking: BookingItem): Promise<void> {
  rescheduleBooking.value = booking
  rescheduleError.value = ''
  rescheduleStartAt.value = ''
  rescheduleDate.value = booking.start_at.slice(0, 10)
  await fetchRescheduleSlots()
}

async function fetchRescheduleSlots(): Promise<void> {
  const target = rescheduleBooking.value
  if (!target || !rescheduleDate.value) return
  loadingRescheduleSlots.value = true
  rescheduleStartAt.value = ''
  try {
    const res = await customerApi.getAvailability(
      target.salon_slug,
      target.service_id,
      rescheduleDate.value,
    )
    rescheduleSlots.value = res.slots
    if (res.slots[0]) {
      rescheduleStartAt.value = res.slots[0].start_at
    }
  } catch (err) {
    rescheduleSlots.value = []
    rescheduleError.value = errorMessage(err, 'دریافت ساعت‌های آزاد ناموفق بود.')
  } finally {
    loadingRescheduleSlots.value = false
  }
}

async function submitReschedule(): Promise<void> {
  const target = rescheduleBooking.value
  if (!target || !rescheduleStartAt.value) {
    rescheduleError.value = 'یک ساعت آزاد را انتخاب کنید.'
    return
  }
  submittingReschedule.value = true
  rescheduleError.value = ''
  try {
    const updated = await customerApi.rescheduleBooking(target.id, rescheduleStartAt.value)
    rescheduleBooking.value = null
    if (selectedBooking.value?.id === updated.id) {
      selectedBooking.value = updated
    }
    pushToast('success', 'زمان نوبت با موفقیت تغییر یافت.')
    await loadBookings()
  } catch (err) {
    rescheduleError.value = errorMessage(err, 'تغییر زمان نوبت ناموفق بود.')
  } finally {
    submittingReschedule.value = false
  }
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    if (cancelModalBooking.value) cancelModalBooking.value = null
    else if (rescheduleBooking.value) rescheduleBooking.value = null
    else if (newBookingOpen.value) newBookingOpen.value = false
    else if (selectedBooking.value) selectedBooking.value = null
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
  void loadBookings()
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
  <CustomerLayout
    eyebrow="داشبورد مشتری"
    title="نوبت‌های من"
    subtitle="مدیریت رزروهای پیشِ‌رو و گذشته، رزرو نوبت جدید، تغییر زمان یا لغو نوبت."
  >
    <div v-if="loading" class="skeleton-wrap" role="status" aria-busy="true">
      <p class="visually-hidden">در حال دریافت نوبت‌های شما…</p>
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
      <button class="primary-btn" type="button" @click="loadBookings()">تلاش دوباره</button>
    </div>

    <template v-else>
      <section class="stats-grid" aria-label="خلاصه نوبت‌ها">
        <article v-for="card in kpiCards" :key="card.key" class="stat-card">
          <p class="stat-label">{{ card.label }}</p>
          <p class="stat-value tabular">{{ card.value }}</p>
          <p class="stat-note">{{ card.note }}</p>
        </article>
      </section>

      <section class="panel" aria-live="polite">
        <div class="toolbar">
          <div class="filter-tabs" role="tablist" aria-label="فیلتر وضعیت نوبت‌ها">
            <button
              v-for="tab in FILTER_TABS"
              :key="tab.key"
              type="button"
              role="tab"
              class="filter-tab"
              :class="{ 'filter-tab--active': activeTab === tab.key }"
              :aria-selected="activeTab === tab.key"
              @click="activeTab = tab.key"
            >
              {{ tab.label }}
            </button>
          </div>

          <div class="toolbar-actions">
            <input
              v-model="searchQuery"
              type="search"
              class="search-input"
              placeholder="جستجو با نام سالن یا خدمت…"
              aria-label="جستجو در نوبت‌ها"
            />
            <button class="secondary-btn" type="button" @click="loadBookings(true)">
              به‌روزرسانی
            </button>
            <button class="primary-btn" type="button" data-testid="new-booking-btn" @click="openNewBookingModal">
              رزرو نوبت جدید
            </button>
          </div>
        </div>

        <div v-if="bookings.length === 0" class="empty-state">
          <h2>هنوز نوبتی ثبت نکرده‌اید</h2>
          <p>می‌توانید از فهرست سالن‌های فعال زیبایی، اولین نوبت خود را در چند ثانیه رزرو کنید.</p>
          <button class="primary-btn" type="button" @click="openNewBookingModal">
            رزرو اولین نوبت
          </button>
        </div>

        <div v-else-if="filteredBookings.length === 0" class="empty-state">
          <p>هیچ نوبتی با فیلتر انتخاب‌شده پیدا نشد.</p>
          <button
            class="secondary-btn"
            type="button"
            @click="
              activeTab = 'all';
              searchQuery = ''
            "
          >
            نمایش همه نوبت‌ها
          </button>
        </div>

        <div v-else class="table-shell">
          <div class="table-scroll">
            <table>
              <caption class="visually-hidden">فهرست نوبت‌های مشتری</caption>
              <thead>
                <tr>
                  <th scope="col">خدمت و سالن</th>
                  <th scope="col">زمان نوبت</th>
                  <th scope="col">مدت</th>
                  <th scope="col">مبلغ</th>
                  <th scope="col">وضعیت</th>
                  <th scope="col">عملیات</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="booking in filteredBookings" :key="booking.id" class="booking-row">
                  <td data-label="خدمت و سالن">
                    <div class="service-cell">
                      <strong>{{ booking.service_name }}</strong>
                      <span class="muted-sub">{{ booking.salon_name }}</span>
                    </div>
                  </td>
                  <td class="tabular" data-label="زمان نوبت">
                    {{ formatDateTime(booking.start_at, booking.salon_timezone) }}
                  </td>
                  <td class="tabular" data-label="مدت">
                    {{ formatNumber(booking.duration_minutes) }} دقیقه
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
                  <td data-label="عملیات">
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
                          class="action-link"
                          @click="openReschedule(booking)"
                        >
                          تغییر زمان
                        </button>
                        <button
                          type="button"
                          class="action-link action-link--danger"
                          @click="openCancelConfirm(booking)"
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

    <!-- Detail Drawer -->
    <div v-if="selectedBooking" class="modal-backdrop" @click.self="selectedBooking = null">
      <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="booking-detail-title">
        <header class="drawer-head">
          <div>
            <p class="drawer-eyebrow">جزئیات رزرو</p>
            <h2 id="booking-detail-title">{{ selectedBooking.service_name }}</h2>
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
              <dt>سالن</dt>
              <dd>{{ selectedBooking.salon_name }}</dd>
            </div>
            <div>
              <dt>تاریخ و ساعت شروع</dt>
              <dd class="tabular">
                {{ formatDateTime(selectedBooking.start_at, selectedBooking.salon_timezone) }}
              </dd>
            </div>
            <div>
              <dt>مدت زمان و بافر</dt>
              <dd class="tabular">
                {{ formatNumber(selectedBooking.duration_minutes) }} دقیقه
                <span v-if="selectedBooking.buffer_after_minutes > 0">
                  (+ {{ formatNumber(selectedBooking.buffer_after_minutes) }} دقیقه استراحت سالن)
                </span>
              </dd>
            </div>
            <div>
              <dt>مبلغ ثبت‌شده</dt>
              <dd class="tabular">{{ formatPrice(selectedBooking.price_minor) }}</dd>
            </div>
            <div>
              <dt>منطقه زمانی سالن</dt>
              <dd dir="ltr" class="mono">{{ selectedBooking.salon_timezone }}</dd>
            </div>
            <div>
              <dt>وضعیت</dt>
              <dd>{{ bookingStatusLabel(selectedBooking.status) }}</dd>
            </div>
            <div v-if="selectedBooking.notes">
              <dt>یادداشت مشتری</dt>
              <dd>{{ selectedBooking.notes }}</dd>
            </div>
            <div v-if="selectedBooking.cancellation_reason">
              <dt>دلیل لغو</dt>
              <dd>{{ selectedBooking.cancellation_reason }}</dd>
            </div>
          </dl>

          <div class="events-block">
            <h3>تاریخچهٔ رویدادها</h3>
            <ul class="events-list">
              <li v-for="ev in selectedBooking.events" :key="ev.id">
                <span>{{ ev.note || bookingStatusLabel(ev.event_type) }}</span>
                <span class="tabular event-time">
                  {{ formatDateTime(ev.created_at, selectedBooking.salon_timezone) }}
                </span>
              </li>
            </ul>
          </div>
        </div>
      </aside>
    </div>

    <!-- New Booking Modal -->
    <div v-if="newBookingOpen" class="modal-backdrop" @click.self="newBookingOpen = false">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="new-booking-title">
        <header class="drawer-head">
          <h2 id="new-booking-title">رزرو نوبت جدید</h2>
          <button
            type="button"
            class="close-btn"
            aria-label="بستن"
            @click="newBookingOpen = false"
          >
            ×
          </button>
        </header>

        <form class="modal-form" @submit.prevent="submitNewBooking">
          <div v-if="bookingError" class="form-alert" role="alert">{{ bookingError }}</div>

          <div class="field">
            <label for="booking-salon">انتخاب سالن</label>
            <select id="booking-salon" v-model="bookingForm.salonId" :disabled="loadingSalons">
              <option v-for="s in salons" :key="s.id" :value="s.id">
                {{ s.name }} ({{ s.city }})
              </option>
            </select>
          </div>

          <div class="field">
            <label for="booking-service">انتخاب خدمت</label>
            <select id="booking-service" v-model="bookingForm.serviceId">
              <option v-for="svc in selectedSalonServices" :key="svc.id" :value="svc.id">
                {{ svc.name }} — {{ formatNumber(svc.duration_minutes) }} دقیقه —
                {{ formatPrice(svc.price_minor) }}
              </option>
            </select>
          </div>

          <div class="field">
            <label for="booking-date">تاریخ مراجعه</label>
            <input id="booking-date" v-model="bookingForm.date" type="date" dir="ltr" required />
          </div>

          <div class="field">
            <label>ساعت‌های آزاد</label>
            <p v-if="loadingSlots" class="helper-text">در حال بررسی ظرفیت سالن…</p>
            <p v-else-if="availableSlots.length === 0" class="helper-text">
              در این تاریخ ساعت آزادی وجود ندارد. روز دیگری را انتخاب کنید.
            </p>
            <div v-else class="slot-grid">
              <button
                v-for="slot in availableSlots"
                :key="slot.start_at"
                type="button"
                class="slot-btn tabular"
                :class="{ 'slot-btn--active': bookingForm.startAt === slot.start_at }"
                @click="bookingForm.startAt = slot.start_at"
              >
                {{ slot.local_time }}
              </button>
            </div>
          </div>

          <div class="field">
            <label for="booking-notes">توضیحات (اختیاری)</label>
            <textarea
              id="booking-notes"
              v-model="bookingForm.notes"
              rows="2"
              maxlength="300"
              placeholder="نکتهٔ خاصی برای آرایشگر بنویسید…"
            ></textarea>
          </div>

          <div class="modal-actions">
            <button type="button" class="secondary-btn" @click="newBookingOpen = false">
              انصراف
            </button>
            <button
              type="submit"
              class="primary-btn"
              :disabled="submittingBooking || !bookingForm.startAt"
            >
              {{ submittingBooking ? 'در حال ثبت…' : 'تأیید و ثبت نوبت' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Reschedule Modal -->
    <div v-if="rescheduleBooking" class="modal-backdrop" @click.self="rescheduleBooking = null">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="reschedule-title">
        <header class="drawer-head">
          <h2 id="reschedule-title">تغییر زمان نوبت</h2>
          <button
            type="button"
            class="close-btn"
            aria-label="بستن"
            @click="rescheduleBooking = null"
          >
            ×
          </button>
        </header>

        <form class="modal-form" @submit.prevent="submitReschedule">
          <p class="helper-text">
            {{ rescheduleBooking.service_name }} · {{ rescheduleBooking.salon_name }}
          </p>
          <div v-if="rescheduleError" class="form-alert" role="alert">{{ rescheduleError }}</div>

          <div class="field">
            <label for="reschedule-date">تاریخ جدید</label>
            <input
              id="reschedule-date"
              v-model="rescheduleDate"
              type="date"
              dir="ltr"
              required
              @change="fetchRescheduleSlots"
            />
          </div>

          <div class="field">
            <label>ساعت‌های آزاد</label>
            <p v-if="loadingRescheduleSlots" class="helper-text">در حال دریافت ساعت‌ها…</p>
            <p v-else-if="rescheduleSlots.length === 0" class="helper-text">
              ساعت آزادی در این روز موجود نیست.
            </p>
            <div v-else class="slot-grid">
              <button
                v-for="slot in rescheduleSlots"
                :key="slot.start_at"
                type="button"
                class="slot-btn tabular"
                :class="{ 'slot-btn--active': rescheduleStartAt === slot.start_at }"
                @click="rescheduleStartAt = slot.start_at"
              >
                {{ slot.local_time }}
              </button>
            </div>
          </div>

          <div class="modal-actions">
            <button type="button" class="secondary-btn" @click="rescheduleBooking = null">
              انصراف
            </button>
            <button
              type="submit"
              class="primary-btn"
              :disabled="submittingReschedule || !rescheduleStartAt"
            >
              {{ submittingReschedule ? 'در حال ثبت…' : 'ذخیره زمان جدید' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Cancel Modal -->
    <div v-if="cancelModalBooking" class="modal-backdrop" @click.self="cancelModalBooking = null">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="cancel-title">
        <header class="drawer-head">
          <h2 id="cancel-title">لغو نوبت</h2>
          <button
            type="button"
            class="close-btn"
            aria-label="بستن"
            @click="cancelModalBooking = null"
          >
            ×
          </button>
        </header>

        <form class="modal-form" @submit.prevent="confirmCancel">
          <p class="helper-text">
            آیا از لغو نوبت «{{ cancelModalBooking.service_name }}» در
            {{ cancelModalBooking.salon_name }} مطمئن هستید؟
          </p>
          <div class="field">
            <label for="cancel-reason">دلیل لغو (اختیاری)</label>
            <input
              id="cancel-reason"
              v-model="cancelReason"
              type="text"
              maxlength="240"
              placeholder="مثلاً تغییر برنامه شخصی"
            />
          </div>
          <div class="modal-actions">
            <button type="button" class="secondary-btn" @click="cancelModalBooking = null">
              بازگشت
            </button>
            <button
              type="submit"
              class="danger-btn"
              :disabled="cancellingId === cancelModalBooking.id"
            >
              {{ cancellingId === cancelModalBooking.id ? 'در حال لغو…' : 'تأیید لغو نوبت' }}
            </button>
          </div>
        </form>
      </div>
    </div>

    <!-- Toasts -->
    <div class="toast-region" aria-live="polite" aria-atomic="true">
      <div v-for="toast in toasts" :key="toast.id" class="toast" :class="`toast--${toast.kind}`">
        <span>{{ toast.text }}</span>
        <button type="button" class="toast-close" aria-label="بستن اعلان" @click="dismissToast(toast.id)">
          ×
        </button>
      </div>
    </div>
  </CustomerLayout>
</template>

<style scoped>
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
  color: var(--color-text);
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
  white-space: nowrap;
  cursor: pointer;
}

.primary-btn {
  color: #fff;
  background: var(--color-primary);
  border: 0;
}

.primary-btn:hover:not(:disabled) {
  background: var(--color-primary-strong);
}

.primary-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.secondary-btn {
  color: var(--color-primary-strong);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
}

.secondary-btn:hover {
  background: var(--color-primary-soft);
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

.service-cell {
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

.action-link:hover {
  text-decoration: underline;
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

.empty-state h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.empty-state p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.alert,
.form-alert {
  padding: var(--space-3) var(--space-4);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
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

.modal {
  width: min(100%, 32rem);
  max-height: 90vh;
  overflow-y: auto;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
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
  line-height: 1;
  cursor: pointer;
}

.drawer-body,
.modal-form {
  display: grid;
  gap: var(--space-4);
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

.mono {
  font-family: ui-monospace, monospace;
  font-size: var(--text-xs);
}

.events-block h3 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
}

.events-list {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--text-xs);
}

.events-list li {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  color: var(--color-text-muted);
}

.field {
  display: grid;
  gap: 0.4rem;
}

.field label {
  font-size: var(--text-xs);
  font-weight: 700;
}

.field input,
.field select,
.field textarea {
  width: 100%;
  padding: 0.6rem 0.8rem;
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.helper-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.slot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(4.75rem, 1fr));
  gap: 0.5rem;
}

.slot-btn {
  min-height: 2.35rem;
  padding: 0.4rem 0.6rem;
  color: var(--color-text);
  background: #fbf7f8;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
}

.slot-btn--active {
  color: #fff;
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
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
