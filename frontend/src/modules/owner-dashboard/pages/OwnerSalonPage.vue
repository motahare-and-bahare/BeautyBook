<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import OwnerLayout from '@/modules/owner-dashboard/components/OwnerLayout.vue'
import { ApiError } from '@/services/api/client'
import { ownerApi } from '@/services/api/owner'

const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const saveSuccess = ref('')
const saveError = ref('')
const slug = ref('')

const form = reactive({
  name: '',
  description: '',
  city: '',
  address: '',
  phone: '',
  timezone: 'Asia/Tehran',
  is_published: true,
})

const TIMEZONES = ['Asia/Tehran', 'Europe/Istanbul', 'Asia/Dubai', 'Europe/London', 'UTC']

async function loadSalon(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const salon = await ownerApi.getSalon()
    slug.value = salon.slug
    form.name = salon.name
    form.description = salon.description
    form.city = salon.city
    form.address = salon.address
    form.phone = salon.phone
    form.timezone = salon.timezone
    form.is_published = salon.is_published
  } catch (err) {
    loadError.value =
      err instanceof ApiError && err.code === 'SALON_NOT_FOUND'
        ? 'سالنی برای این حساب یافت نشد.'
        : 'دریافت مشخصات سالن ناموفق بود.'
  } finally {
    loading.value = false
  }
}

async function saveSalon(): Promise<void> {
  if (saving.value) return
  saveSuccess.value = ''
  saveError.value = ''
  saving.value = true
  try {
    const updated = await ownerApi.updateSalon({ ...form })
    slug.value = updated.slug
    saveSuccess.value = 'مشخصات سالن با موفقیت ذخیره شد.'
  } catch (err) {
    saveError.value =
      err instanceof ApiError && err.code === 'VALIDATION_ERROR'
        ? 'لطفاً فیلدهای فرم را به درستی تکمیل کنید.'
        : 'ذخیره تغییرات سالن ناموفق بود.'
  } finally {
    saving.value = false
  }
}

onMounted(loadSalon)
</script>

<template>
  <OwnerLayout
    eyebrow="پیکربندی سالن"
    title="پروفایل سالن"
    subtitle="اطلاعات عمومی سالن، نشانی، منطقه زمانی و وضعیت انتشار عمومی را مدیریت کنید."
  >
    <div v-if="loading" class="card" role="status">در حال دریافت اطلاعات سالن…</div>

    <div v-else-if="loadError" class="alert-error" role="alert">
      <p>{{ loadError }}</p>
      <button class="primary-btn" type="button" @click="loadSalon">تلاش دوباره</button>
    </div>

    <section v-else class="card">
      <form class="salon-form" @submit.prevent="saveSalon">
        <div v-if="saveSuccess" class="alert-success" role="status">{{ saveSuccess }}</div>
        <div v-if="saveError" class="alert-error" role="alert">{{ saveError }}</div>

        <div class="grid-2">
          <div class="field">
            <label for="salon-name">نام سالن</label>
            <input id="salon-name" v-model="form.name" type="text" required minlength="2" />
          </div>
          <div class="field">
            <label for="salon-slug">شناسه یکتا (Slug)</label>
            <input id="salon-slug" :value="slug" type="text" dir="ltr" disabled />
          </div>
        </div>

        <div class="field">
          <label for="salon-desc">توضیحات معرفی سالن</label>
          <textarea id="salon-desc" v-model="form.description" rows="3" maxlength="500"></textarea>
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="salon-city">شهر</label>
            <input id="salon-city" v-model="form.city" type="text" required />
          </div>
          <div class="field">
            <label for="salon-phone">تلفن سالن</label>
            <input id="salon-phone" v-model="form.phone" type="tel" dir="ltr" required />
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="salon-address">نشانی کامل</label>
            <input id="salon-address" v-model="form.address" type="text" required />
          </div>
          <div class="field">
            <label for="salon-tz">منطقه زمانی (IANA)</label>
            <select id="salon-tz" v-model="form.timezone" dir="ltr">
              <option v-for="tz in TIMEZONES" :key="tz" :value="tz">{{ tz }}</option>
            </select>
          </div>
        </div>

        <label class="checkbox-row">
          <input v-model="form.is_published" type="checkbox" />
          <span>سالن به‌صورت عمومی منتشر شود و برای مشتریان قابل رزرو باشد</span>
        </label>

        <p class="note">
          تغییر نام یا منطقه زمانی سالن هیچ‌گاه اسنپ‌شات نوبت‌های ثبت‌شدهٔ قبلی را تغییر نمی‌دهد.
        </p>

        <div class="actions">
          <button class="primary-btn" type="submit" :disabled="saving">
            {{ saving ? 'در حال ذخیره…' : 'ذخیره تغییرات سالن' }}
          </button>
        </div>
      </form>
    </section>
  </OwnerLayout>
</template>

<style scoped>
.card {
  padding: clamp(1.25rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.salon-form {
  display: grid;
  gap: var(--space-4);
}

.grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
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
  padding: 0.6rem 0.85rem;
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.field input:disabled {
  background: #f8f1f3;
  color: var(--color-text-muted);
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.primary-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.65rem;
  padding: 0.6rem 1.25rem;
  color: #fff;
  background: var(--color-primary);
  border: 0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: 700;
  cursor: pointer;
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

@media (max-width: 720px) {
  .grid-2 {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
