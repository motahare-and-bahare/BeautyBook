<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import OwnerLayout from '@/modules/owner-dashboard/components/OwnerLayout.vue'
import { ApiError } from '@/services/api/client'
import { ownerApi, type TimeOffEntry, type WorkingHourEntry } from '@/services/api/owner'

const loading = ref(false)
const loadError = ref('')
const timezone = ref('Asia/Tehran')
const workingHours = ref<WorkingHourEntry[]>([])
const timeOffs = ref<TimeOffEntry[]>([])

const savingHours = ref(false)
const hoursMessage = ref('')
const hoursError = ref('')

const addingTimeOff = ref(false)
const timeOffError = ref('')
const deletingTimeOffId = ref<string | null>(null)
const timeOffForm = reactive({
  title: '',
  date: new Date(Date.now() + 2 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10),
  startTime: '13:00',
  endTime: '15:00',
})

const DAY_LABELS: Readonly<Record<number, string>> = {
  6: 'شنبه',
  0: 'یکشنبه',
  1: 'دوشنبه',
  2: 'سه‌شنبه',
  3: 'چهارشنبه',
  4: 'پنج‌شنبه',
  5: 'جمعه',
}

const DAY_ORDER = [6, 0, 1, 2, 3, 4, 5]

function formatDateTime(iso: string): string {
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  return new Intl.DateTimeFormat('fa-IR', {
    timeZone: timezone.value,
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt)
}

async function loadAvailability(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const res = await ownerApi.getAvailability()
    timezone.value = res.timezone
    const byDay = new Map(res.working_hours.map((entry) => [entry.day_of_week, entry]))
    workingHours.value = DAY_ORDER.map(
      (day) =>
        byDay.get(day) ?? {
          day_of_week: day,
          is_open: day !== 5,
          start_time: '09:30',
          end_time: '19:00',
        },
    )
    timeOffs.value = res.time_off
  } catch {
    loadError.value = 'دریافت ساعات کاری سالن ناموفق بود.'
  } finally {
    loading.value = false
  }
}

async function saveWorkingHours(): Promise<void> {
  if (savingHours.value) return
  hoursMessage.value = ''
  hoursError.value = ''
  savingHours.value = true
  try {
    await ownerApi.updateWorkingHours(workingHours.value)
    hoursMessage.value = 'برنامه هفتگی سالن ذخیره شد.'
  } catch (err) {
    hoursError.value =
      err instanceof ApiError
        ? 'ساعت پایان باید بعد از ساعت شروع باشد.'
        : 'ذخیره برنامه هفتگی ناموفق بود.'
  } finally {
    savingHours.value = false
  }
}

async function addTimeOff(): Promise<void> {
  if (addingTimeOff.value) return
  timeOffError.value = ''
  if (!timeOffForm.title.trim()) {
    timeOffError.value = 'عنوان زمان مسدودشده را وارد کنید.'
    return
  }
  const startIso = new Date(`${timeOffForm.date}T${timeOffForm.startTime}:00+03:30`).toISOString()
  const endIso = new Date(`${timeOffForm.date}T${timeOffForm.endTime}:00+03:30`).toISOString()
  if (Date.parse(endIso) <= Date.parse(startIso)) {
    timeOffError.value = 'ساعت پایان باید بعد از ساعت شروع باشد.'
    return
  }

  addingTimeOff.value = true
  try {
    await ownerApi.createTimeOff({
      title: timeOffForm.title.trim(),
      start_at: startIso,
      end_at: endIso,
    })
    timeOffForm.title = ''
    await loadAvailability()
  } catch {
    timeOffError.value = 'ثبت زمان مسدودشده ناموفق بود.'
  } finally {
    addingTimeOff.value = false
  }
}

async function removeTimeOff(id: string): Promise<void> {
  if (deletingTimeOffId.value) return
  deletingTimeOffId.value = id
  try {
    await ownerApi.deleteTimeOff(id)
    await loadAvailability()
  } finally {
    deletingTimeOffId.value = null
  }
}

onMounted(loadAvailability)
</script>

<template>
  <OwnerLayout
    eyebrow="تقویم و ظرفیت"
    title="ساعات کاری و مرخصی"
    subtitle="تنظیم برنامهٔ هفتگی سالن و بازه‌های زمانی مسدودشده جهت جلوگیری از رزرو در ساعات تعطیل."
  >
    <div v-if="loading" class="card" role="status">در حال دریافت برنامهٔ کاری…</div>

    <div v-else-if="loadError" class="alert-error" role="alert">
      <p>{{ loadError }}</p>
      <button class="primary-btn" type="button" @click="loadAvailability">تلاش دوباره</button>
    </div>

    <div v-else class="availability-grid">
      <section class="card">
        <div class="card-head">
          <div>
            <h2>ساعات کاری هفتگی</h2>
            <p class="sub-note">منطقه زمانی سالن: <span dir="ltr">{{ timezone }}</span></p>
          </div>
        </div>

        <form class="hours-form" @submit.prevent="saveWorkingHours">
          <div v-if="hoursMessage" class="alert-success" role="status">{{ hoursMessage }}</div>
          <div v-if="hoursError" class="alert-error" role="alert">{{ hoursError }}</div>

          <div v-for="row in workingHours" :key="row.day_of_week" class="day-row">
            <label class="day-toggle">
              <input v-model="row.is_open" type="checkbox" />
              <span>{{ DAY_LABELS[row.day_of_week] }}</span>
            </label>

            <div v-if="row.is_open" class="time-pair">
              <input v-model="row.start_time" type="time" dir="ltr" aria-label="ساعت شروع" />
              <span>تا</span>
              <input v-model="row.end_time" type="time" dir="ltr" aria-label="ساعت پایان" />
            </div>
            <span v-else class="closed-label">تعطیل</span>
          </div>

          <div class="actions">
            <button class="primary-btn" type="submit" :disabled="savingHours">
              {{ savingHours ? 'در حال ذخیره…' : 'ذخیره ساعات کاری' }}
            </button>
          </div>
        </form>
      </section>

      <section class="card">
        <h2>مرخصی و ساعات مسدودشده</h2>
        <form class="timeoff-form" @submit.prevent="addTimeOff">
          <div v-if="timeOffError" class="alert-error" role="alert">{{ timeOffError }}</div>

          <div class="field">
            <label for="to-title">عنوان</label>
            <input
              id="to-title"
              v-model="timeOffForm.title"
              type="text"
              placeholder="مثلاً تعطیلی مناسبتی یا استراحت تیم"
              required
            />
          </div>

          <div class="grid-3">
            <div class="field">
              <label for="to-date">تاریخ</label>
              <input id="to-date" v-model="timeOffForm.date" type="date" dir="ltr" required />
            </div>
            <div class="field">
              <label for="to-start">از ساعت</label>
              <input id="to-start" v-model="timeOffForm.startTime" type="time" dir="ltr" required />
            </div>
            <div class="field">
              <label for="to-end">تا ساعت</label>
              <input id="to-end" v-model="timeOffForm.endTime" type="time" dir="ltr" required />
            </div>
          </div>

          <button class="secondary-btn" type="submit" :disabled="addingTimeOff">
            {{ addingTimeOff ? 'در حال ثبت…' : 'افزودن بازه مسدود' }}
          </button>
        </form>

        <ul v-if="timeOffs.length > 0" class="timeoff-list">
          <li v-for="entry in timeOffs" :key="entry.id" class="timeoff-item">
            <div>
              <strong>{{ entry.title }}</strong>
              <p class="sub-note tabular">
                {{ formatDateTime(entry.start_at) }} تا {{ formatDateTime(entry.end_at) }}
              </p>
            </div>
            <button
              type="button"
              class="delete-btn"
              :disabled="deletingTimeOffId === entry.id"
              @click="removeTimeOff(entry.id)"
            >
              حذف
            </button>
          </li>
        </ul>
        <p v-else class="sub-note">بازهٔ مسدودی ثبت نشده است.</p>
      </section>
    </div>
  </OwnerLayout>
</template>

<style scoped>
.availability-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: var(--space-4);
}

.card {
  padding: clamp(1.25rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.card h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.sub-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.hours-form,
.timeoff-form {
  display: grid;
  gap: var(--space-3);
  margin-top: var(--space-4);
}

.day-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: 0.65rem 0;
  border-bottom: 1px solid #f2e8ec;
}

.day-toggle {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
  font-weight: 700;
  cursor: pointer;
}

.time-pair {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.time-pair input,
.field input {
  padding: 0.45rem 0.65rem;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
}

.closed-label {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  font-weight: 700;
}

.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-2);
}

.field {
  display: grid;
  gap: 0.35rem;
}

.field label {
  font-size: var(--text-xs);
  font-weight: 700;
}

.primary-btn,
.secondary-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.5rem;
  padding: 0.5rem 1rem;
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
}

.primary-btn {
  color: #fff;
  background: var(--color-primary);
  border: 0;
}

.secondary-btn {
  color: var(--color-primary-strong);
  background: #fff;
  border: 1px solid var(--color-border);
}

.timeoff-list {
  display: grid;
  gap: var(--space-2);
  margin: var(--space-4) 0 0;
  padding: 0;
  list-style: none;
}

.timeoff-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3);
  background: #fbf7f8;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.delete-btn {
  color: var(--color-danger);
  background: transparent;
  border: 0;
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
}

.tabular {
  font-variant-numeric: tabular-nums;
}

.alert-success {
  padding: var(--space-3);
  color: #14532d;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.alert-error {
  padding: var(--space-3);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

@media (max-width: 960px) {
  .availability-grid,
  .grid-3 {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
