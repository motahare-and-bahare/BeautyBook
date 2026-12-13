<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { getActivePinia } from 'pinia'
import { useRouter } from 'vue-router'

import { fieldErrorLabel, roleLabels, statusLabel } from '@/modules/auth/labels'
import CustomerLayout from '@/modules/customer-dashboard/components/CustomerLayout.vue'
import { ApiError } from '@/services/api/client'
import { customerApi } from '@/services/api/customer'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = getActivePinia() ? useAuthStore() : null

const form = reactive({
  full_name: '',
  phone: '',
})
const saving = ref(false)
const signingOut = ref(false)
const saveMessage = ref('')
const errorMessage = ref('')

const user = computed(() => auth?.user ?? null)

onMounted(async () => {
  if (auth && !auth.loaded) {
    await auth.ensureLoaded()
  }
  if (auth?.user) {
    form.full_name = auth.user.full_name
    form.phone = auth.user.phone ?? ''
  }
})

async function saveProfile(): Promise<void> {
  if (saving.value) return
  saveMessage.value = ''
  errorMessage.value = ''

  const trimmedName = form.full_name.trim()
  if (trimmedName.length < 2 || trimmedName.length > 100) {
    errorMessage.value = 'نام کامل باید بین ۲ تا ۱۰۰ کاراکتر باشد.'
    return
  }

  saving.value = true
  try {
    const updated = await customerApi.updateProfile({
      full_name: trimmedName,
      phone: form.phone.trim() || null,
    })
    auth?.setUser(updated)
    saveMessage.value = 'اطلاعات پروفایل با موفقیت ذخیره شد.'
  } catch (err) {
    if (err instanceof ApiError) {
      const firstField = Object.entries(err.fields)[0]
      errorMessage.value = firstField
        ? fieldErrorLabel(firstField[0], firstField[1])
        : 'ذخیره اطلاعات پروفایل ناموفق بود.'
    } else {
      errorMessage.value = 'ارتباط با سرور برقرار نشد.'
    }
  } finally {
    saving.value = false
  }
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
  <CustomerLayout
    eyebrow="حساب کاربری"
    title="پروفایل من"
    subtitle="مشاهده و ویرایش اطلاعات حساب کاربری و مدیریت نشست فعلی."
  >
    <section v-if="user" class="profile-grid">
      <article class="card">
        <h2>اطلاعات شخصی</h2>
        <form class="profile-form" @submit.prevent="saveProfile">
          <div v-if="saveMessage" class="alert-success" role="status">{{ saveMessage }}</div>
          <div v-if="errorMessage" class="alert-error" role="alert">{{ errorMessage }}</div>

          <div class="field">
            <label for="profile-name">نام و نام خانوادگی</label>
            <input id="profile-name" v-model="form.full_name" type="text" required />
          </div>

          <div class="field">
            <label for="profile-email">ایمیل</label>
            <input id="profile-email" :value="user.email" type="email" dir="ltr" disabled />
          </div>

          <div class="field">
            <label for="profile-phone">شماره تماس</label>
            <input
              id="profile-phone"
              v-model="form.phone"
              type="tel"
              dir="ltr"
              placeholder="09123456789"
            />
          </div>

          <button class="primary-btn" type="submit" :disabled="saving">
            {{ saving ? 'در حال ذخیره…' : 'ذخیره تغییرات' }}
          </button>
        </form>
      </article>

      <article class="card">
        <h2>وضعیت حساب و نشست</h2>
        <dl class="meta-list">
          <div>
            <dt>نقش‌های حساب</dt>
            <dd>{{ roleLabels(user.roles) }}</dd>
          </div>
          <div>
            <dt>وضعیت حساب</dt>
            <dd>{{ statusLabel(user.status) }}</dd>
          </div>
          <div>
            <dt>شناسهٔ کاربر</dt>
            <dd class="mono" dir="ltr">{{ user.id }}</dd>
          </div>
        </dl>

        <div class="actions">
          <button
            class="danger-btn"
            type="button"
            :disabled="signingOut"
            @click="handleLogout"
          >
            {{ signingOut ? 'در حال خروج…' : 'خروج از حساب' }}
          </button>
        </div>
      </article>
    </section>

    <section v-else class="card" role="status">
      <p>اطلاعات حساب در دسترس نیست.</p>
    </section>
  </CustomerLayout>
</template>

<style scoped>
.profile-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
  gap: var(--space-4);
}

.card {
  display: flex;
  flex-direction: column;
  padding: clamp(1.25rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.card h2 {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
}

.profile-form {
  display: grid;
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

.field input {
  width: 100%;
  min-height: 2.65rem;
  padding: 0.55rem 0.85rem;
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

.primary-btn,
.danger-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.65rem;
  padding: 0.6rem 1.25rem;
  color: #fff;
  border: 0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.primary-btn {
  background: var(--color-primary);
}

.primary-btn:hover:not(:disabled) {
  background: var(--color-primary-strong);
}

.danger-btn {
  background: var(--color-danger);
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

.meta-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
}

.meta-list div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid #f2e8ec;
  font-size: var(--text-sm);
}

.meta-list dt {
  color: var(--color-text-muted);
}

.meta-list dd {
  margin: 0;
  font-weight: 700;
}

.mono {
  font-family: ui-monospace, monospace;
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.actions {
  margin-top: auto;
  padding-top: var(--space-4);
}

@media (max-width: 900px) {
  .profile-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
