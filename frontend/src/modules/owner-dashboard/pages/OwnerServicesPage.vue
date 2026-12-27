<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import OwnerLayout from '@/modules/owner-dashboard/components/OwnerLayout.vue'
import { ApiError } from '@/services/api/client'
import { ownerApi, type OwnerService } from '@/services/api/owner'

const services = ref<OwnerService[]>([])
const loading = ref(false)
const loadError = ref('')
const modalOpen = ref(false)
const editingId = ref<string | null>(null)
const saving = ref(false)
const formError = ref('')
const togglingId = ref<string | null>(null)

const form = reactive({
  name: '',
  description: '',
  duration_minutes: 60,
  buffer_after_minutes: 10,
  price_minor: 500000,
  is_active: true,
})

const numberFormatter = new Intl.NumberFormat('fa-IR')

function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

function formatPrice(minor: number): string {
  return `${numberFormatter.format(minor)} تومان`
}

async function loadServices(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const res = await ownerApi.listServices()
    services.value = res.items
  } catch {
    loadError.value = 'دریافت فهرست خدمات ناموفق بود.'
  } finally {
    loading.value = false
  }
}

function openCreateModal(): void {
  editingId.value = null
  form.name = ''
  form.description = ''
  form.duration_minutes = 60
  form.buffer_after_minutes = 10
  form.price_minor = 500000
  form.is_active = true
  formError.value = ''
  modalOpen.value = true
}

function openEditModal(svc: OwnerService): void {
  editingId.value = svc.id
  form.name = svc.name
  form.description = svc.description
  form.duration_minutes = svc.duration_minutes
  form.buffer_after_minutes = svc.buffer_after_minutes
  form.price_minor = svc.price_minor
  form.is_active = svc.is_active
  formError.value = ''
  modalOpen.value = true
}

async function saveService(): Promise<void> {
  if (saving.value) return
  formError.value = ''
  if (form.name.trim().length < 2) {
    formError.value = 'نام خدمت باید حداقل ۲ کاراکتر باشد.'
    return
  }
  if (!Number.isInteger(form.duration_minutes) || form.duration_minutes < 5) {
    formError.value = 'مدت خدمت باید حداقل ۵ دقیقه و به‌صورت عدد صحیح باشد.'
    return
  }
  if (!Number.isInteger(form.price_minor) || form.price_minor < 0) {
    formError.value = 'قیمت باید یک عدد صحیح نامنفی باشد.'
    return
  }

  saving.value = true
  try {
    if (editingId.value) {
      await ownerApi.updateService(editingId.value, {
        name: form.name.trim(),
        description: form.description.trim(),
        duration_minutes: form.duration_minutes,
        buffer_after_minutes: form.buffer_after_minutes,
        price_minor: form.price_minor,
        is_active: form.is_active,
      })
    } else {
      await ownerApi.createService({
        name: form.name.trim(),
        description: form.description.trim(),
        duration_minutes: form.duration_minutes,
        buffer_after_minutes: form.buffer_after_minutes,
        price_minor: form.price_minor,
        is_active: form.is_active,
      })
    }
    modalOpen.value = false
    await loadServices()
  } catch (err) {
    formError.value =
      err instanceof ApiError ? 'مقادیر واردشده معتبر نیستند.' : 'ذخیره خدمت ناموفق بود.'
  } finally {
    saving.value = false
  }
}

async function toggleActive(svc: OwnerService): Promise<void> {
  if (togglingId.value) return
  togglingId.value = svc.id
  try {
    await ownerApi.updateService(svc.id, { is_active: !svc.is_active })
    await loadServices()
  } finally {
    togglingId.value = null
  }
}

onMounted(loadServices)
</script>

<template>
  <OwnerLayout
    eyebrow="کاتالوگ سالن"
    title="خدمات و تعرفه‌ها"
    subtitle="تعریف خدمات، مدت‌زمان، بافر استراحت بین نوبت‌ها و تعرفه به واحد صحیح تومان."
  >
    <section class="panel">
      <div class="toolbar">
        <p class="toolbar-note">
          تغییر قیمت یا غیرفعال‌کردن یک خدمت روی اسنپ‌شات نوبت‌های ثبت‌شدهٔ قبلی تأثیری نمی‌گذارد.
        </p>
        <button class="primary-btn" type="button" data-testid="add-service-btn" @click="openCreateModal">
          افزودن خدمت جدید
        </button>
      </div>

      <div v-if="loading" class="state">در حال دریافت فهرست خدمات…</div>
      <div v-else-if="loadError" class="alert-error" role="alert">
        <p>{{ loadError }}</p>
        <button class="primary-btn" type="button" @click="loadServices">تلاش دوباره</button>
      </div>
      <div v-else-if="services.length === 0" class="empty-state">
        <p>هنوز هیچ خدمتی برای سالن تعریف نکرده‌اید.</p>
        <button class="primary-btn" type="button" @click="openCreateModal">ثبت اولین خدمت</button>
      </div>
      <div v-else class="table-shell">
        <div class="table-scroll">
          <table>
            <caption class="visually-hidden">فهرست خدمات سالن</caption>
            <thead>
              <tr>
                <th scope="col">نام خدمت</th>
                <th scope="col">مدت</th>
                <th scope="col">بافر پس از خدمت</th>
                <th scope="col">تعرفه</th>
                <th scope="col">وضعیت</th>
                <th scope="col">عملیات</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="svc in services" :key="svc.id">
                <td data-label="نام خدمت">
                  <div class="svc-cell">
                    <strong>{{ svc.name }}</strong>
                    <span v-if="svc.description" class="muted-sub">{{ svc.description }}</span>
                  </div>
                </td>
                <td class="tabular" data-label="مدت">{{ formatNumber(svc.duration_minutes) }} دقیقه</td>
                <td class="tabular" data-label="بافر">{{ formatNumber(svc.buffer_after_minutes) }} دقیقه</td>
                <td class="tabular" data-label="تعرفه">{{ formatPrice(svc.price_minor) }}</td>
                <td data-label="وضعیت">
                  <span class="status-label" :class="svc.is_active ? 'status-label--active' : 'status-label--muted'">
                    <span class="status-dot" aria-hidden="true"></span>
                    {{ svc.is_active ? 'فعال' : 'غیرفعال' }}
                  </span>
                </td>
                <td data-label="عملیات">
                  <div class="row-actions">
                    <button type="button" class="action-link" @click="openEditModal(svc)">
                      ویرایش
                    </button>
                    <button
                      type="button"
                      class="action-link"
                      :disabled="togglingId === svc.id"
                      @click="toggleActive(svc)"
                    >
                      {{ svc.is_active ? 'غیرفعال‌سازی' : 'فعال‌سازی' }}
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <div v-if="modalOpen" class="modal-backdrop" @click.self="modalOpen = false">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="service-modal-title">
        <header class="modal-head">
          <h2 id="service-modal-title">{{ editingId ? 'ویرایش خدمت' : 'افزودن خدمت جدید' }}</h2>
          <button type="button" class="close-btn" aria-label="بستن" @click="modalOpen = false">×</button>
        </header>

        <form class="modal-form" @submit.prevent="saveService">
          <div v-if="formError" class="alert-error" role="alert">{{ formError }}</div>

          <div class="field">
            <label for="svc-name">نام خدمت</label>
            <input id="svc-name" v-model="form.name" type="text" required />
          </div>

          <div class="field">
            <label for="svc-desc">توضیحات</label>
            <textarea id="svc-desc" v-model="form.description" rows="2" maxlength="300"></textarea>
          </div>

          <div class="grid-3">
            <div class="field">
              <label for="svc-duration">مدت (دقیقه)</label>
              <input id="svc-duration" v-model.number="form.duration_minutes" type="number" min="5" max="480" required />
            </div>
            <div class="field">
              <label for="svc-buffer">بافر (دقیقه)</label>
              <input id="svc-buffer" v-model.number="form.buffer_after_minutes" type="number" min="0" max="120" required />
            </div>
            <div class="field">
              <label for="svc-price">قیمت (تومان)</label>
              <input id="svc-price" v-model.number="form.price_minor" type="number" min="0" step="1000" required />
            </div>
          </div>

          <label class="checkbox-row">
            <input v-model="form.is_active" type="checkbox" />
            <span>این خدمت برای رزرو مشتریان فعال باشد</span>
          </label>

          <div class="modal-actions">
            <button type="button" class="secondary-btn" @click="modalOpen = false">انصراف</button>
            <button type="submit" class="primary-btn" :disabled="saving">
              {{ saving ? 'در حال ذخیره…' : 'ذخیره خدمت' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </OwnerLayout>
</template>

<style scoped>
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

.toolbar-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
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
  background: #fff;
  border: 1px solid var(--color-border);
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
}

th {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  font-weight: 800;
}

.svc-cell {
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

.status-label--muted {
  color: var(--color-text-muted);
}

.row-actions {
  display: flex;
  gap: 0.75rem;
}

.action-link {
  padding: 0.2rem 0.3rem;
  color: var(--color-primary-strong);
  background: transparent;
  border: 0;
  font-size: var(--text-xs);
  font-weight: 700;
  cursor: pointer;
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
}

.modal {
  width: min(100%, 34rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-4) var(--space-5);
  border-bottom: 1px solid var(--color-border);
}

.modal-head h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.close-btn {
  width: 2.2rem;
  height: 2.2rem;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 1.25rem;
  cursor: pointer;
}

.modal-form {
  display: grid;
  gap: var(--space-4);
  padding: var(--space-5);
}

.grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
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
.field textarea {
  width: 100%;
  padding: 0.55rem 0.75rem;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

.alert-error {
  padding: var(--space-3);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.empty-state,
.state {
  padding: var(--space-5);
  color: var(--color-text-muted);
}

@media (max-width: 640px) {
  .grid-3 {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
