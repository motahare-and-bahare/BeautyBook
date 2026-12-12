<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getActivePinia } from 'pinia'
import { useRouter } from 'vue-router'

import AdminLayout from '@/modules/admin/components/AdminLayout.vue'
import { roleLabels, statusLabel } from '@/modules/auth/labels'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = getActivePinia() ? useAuthStore() : null
const signingOut = ref(false)
const errorText = ref('')

const dateFormatter = new Intl.DateTimeFormat('fa-IR', {
  dateStyle: 'long',
  timeStyle: 'short',
})

const createdAtText = computed(() => {
  const raw = auth?.user?.created_at
  if (!raw) return '—'
  const parsed = new Date(raw)
  return Number.isNaN(parsed.getTime()) ? raw : dateFormatter.format(parsed)
})

onMounted(async () => {
  if (auth && !auth.loaded) {
    await auth.ensureLoaded()
  }
})

async function handleLogout(): Promise<void> {
  if (!auth || signingOut.value) return
  signingOut.value = true
  errorText.value = ''
  try {
    await auth.logout()
    await router.push({ name: 'login' })
  } catch {
    errorText.value = 'خروج از حساب انجام نشد. دوباره تلاش کنید.'
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <AdminLayout
    eyebrow="پنل مدیریت"
    title="پروفایل مدیر"
    subtitle="مشاهدهٔ اطلاعات حساب مدیر و مدیریت نشست فعال شما در سامانه."
  >
    <section v-if="auth?.user" class="profile-grid">
      <article class="card">
        <div class="card-head">
          <div class="avatar" aria-hidden="true">
            {{ auth.user.full_name.trim().charAt(0) || 'م' }}
          </div>
          <div>
            <h2>{{ auth.user.full_name }}</h2>
            <p class="email" dir="ltr">{{ auth.user.email }}</p>
          </div>
        </div>

        <dl class="meta-list">
          <div>
            <dt>نقش‌های حساب</dt>
            <dd>{{ roleLabels(auth.user.roles) }}</dd>
          </div>
          <div>
            <dt>وضعیت حساب</dt>
            <dd class="status-text">
              <span class="status-dot" aria-hidden="true"></span>
              {{ statusLabel(auth.user.status) }}
            </dd>
          </div>
          <div>
            <dt>تاریخ ایجاد حساب</dt>
            <dd class="tabular">{{ createdAtText }}</dd>
          </div>
          <div>
            <dt>شناسهٔ کاربر</dt>
            <dd class="mono" dir="ltr">{{ auth.user.id }}</dd>
          </div>
        </dl>
      </article>

      <article class="card session-card">
        <h2>نشست و امنیت</h2>
        <p class="session-note">
          نشست شما از طریق کوکی امن <span dir="ltr">HttpOnly</span> و حفاظت
          <span dir="ltr">CSRF</span> مدیریت می‌شود. در دستگاه‌های مشترک پس از پایان کار از حساب خود
          خارج شوید.
        </p>

        <p v-if="errorText" class="error-msg" role="alert">{{ errorText }}</p>

        <div class="actions">
          <button
            class="logout-btn"
            type="button"
            :disabled="signingOut"
            @click="handleLogout"
          >
            {{ signingOut ? 'در حال خروج…' : 'خروج از حساب' }}
          </button>
        </div>
      </article>
    </section>

    <section v-else class="card empty-state" role="status">
      <p>اطلاعات حساب در دسترس نیست.</p>
    </section>
  </AdminLayout>
</template>

<style scoped>
.profile-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
  gap: var(--space-4);
}

.card {
  padding: clamp(1.25rem, 3vw, 1.75rem);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
}

.card-head {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  padding-bottom: var(--space-4);
  margin-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-border);
}

.avatar {
  display: grid;
  flex: 0 0 auto;
  width: 3.25rem;
  height: 3.25rem;
  place-items: center;
  color: var(--color-primary-strong);
  background: var(--color-primary-soft);
  border-radius: var(--radius-md);
  font-size: var(--text-xl);
  font-weight: 800;
}

.card-head h2 {
  margin: 0 0 var(--space-1);
  font-size: var(--text-lg);
}

.email {
  margin: 0;
  color: var(--color-text-muted);
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: var(--text-sm);
}

.meta-list {
  display: grid;
  gap: var(--space-3);
  margin: 0;
}

.meta-list div {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid rgb(231 217 222 / 55%);
}

.meta-list div:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.meta-list dt {
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.meta-list dd {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 700;
}

.status-text {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  color: var(--color-success);
}

.status-dot {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 50%;
  background: currentColor;
}

.tabular {
  font-variant-numeric: tabular-nums;
}

.mono {
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  overflow-wrap: anywhere;
}

.session-card {
  display: flex;
  flex-direction: column;
}

.session-card h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.session-note {
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  line-height: 1.9;
}

.error-msg {
  padding: var(--space-3);
  color: #7f1d1d;
  background: #fff1f0;
  border: 1px solid #f3c4c0;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
}

.actions {
  margin-top: auto;
  padding-top: var(--space-4);
}

.logout-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.75rem;
  padding: 0.6rem var(--space-5);
  color: #fff;
  background: var(--color-danger);
  border: 0;
  border-radius: var(--radius-md);
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  transition: opacity 140ms ease;
}

.logout-btn:hover:not(:disabled) {
  opacity: 0.92;
}

.logout-btn:disabled {
  opacity: 0.65;
  cursor: wait;
}

.empty-state p {
  margin: 0;
  color: var(--color-text-muted);
}

@media (max-width: 900px) {
  .profile-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
