<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { getActivePinia } from 'pinia'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { fieldErrorLabel, roleLabels, statusLabel } from '@/modules/auth/labels'
import { authApi, type AuthUser } from '@/services/api/auth'
import { ApiError } from '@/services/api/client'
import { useAuthStore } from '@/stores/auth'
import { safeRedirect } from '@/utils/redirect'

type FieldName = 'email' | 'password'

const form = reactive({
  email: '',
  password: '',
})

const errors = reactive<Record<FieldName, string>>({
  email: '',
  password: '',
})

const route = useRoute()
const router = useRouter()
const auth = getActivePinia() ? useAuthStore() : null

const formElement = ref<HTMLFormElement | null>(null)
const user = ref<AuthUser | null>(null)
const formError = ref('')
const submitting = ref(false)
const signingOut = ref(false)
const showPassword = ref(false)
const shakeForm = ref(false)
const pageLoading = ref(Boolean(auth && !auth.loaded))

const firstName = computed(() => user.value?.full_name.trim().split(/\s+/)[0] ?? '')

function clearErrors(): void {
  errors.email = ''
  errors.password = ''
}

function triggerShake(): void {
  shakeForm.value = false
  requestAnimationFrame(() => {
    shakeForm.value = true
  })
}

function validate(): boolean {
  clearErrors()
  let valid = true

  const email = form.email.trim()
  if (!email) {
    errors.email = 'ایمیل خود را وارد کنید.'
    valid = false
  } else if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    errors.email = 'ایمیل معتبر وارد کنید.'
    valid = false
  }

  if (!form.password) {
    errors.password = 'رمز عبور را وارد کنید.'
    valid = false
  }

  return valid
}

async function focusFirstInvalid(): Promise<void> {
  await nextTick()
  formElement.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
}

function loginMessage(error: ApiError): string {
  switch (error.code) {
    case 'INVALID_CREDENTIALS':
      return 'ایمیل یا رمز عبور نادرست است. لطفاً اطلاعات خود را بررسی کنید و دوباره تلاش کنید.'
    case 'ACCOUNT_PENDING_APPROVAL':
      return 'درخواست سالن‌داری شما هنوز در حال بررسی است. پس از تأیید می‌توانید وارد شوید.'
    case 'ACCOUNT_REJECTED':
      return 'این حساب تأیید نشده است. اگر فکر می‌کنید اشتباهی رخ داده با پشتیبانی تماس بگیرید.'
    case 'ACCOUNT_SUSPENDED':
      return 'این حساب تعلیق شده است. برای کمک با پشتیبانی تماس بگیرید.'
    case 'RATE_LIMITED':
      return 'تعداد تلاش‌های ورود بیش از حد مجاز است. لطفاً کمی بعد دوباره تلاش کنید.'
    case 'CSRF_INVALID':
      return 'توکن امنیتی شما منقضی شده است. لطفاً دوباره تلاش کنید.'
    case 'VALIDATION_ERROR':
      return 'فیلدهای مشخص‌شده را بررسی کنید و دوباره تلاش کنید.'
    default:
      return 'خطایی رخ داد. لطفاً دوباره تلاش کنید.'
  }
}

function applyError(error: unknown): void {
  if (!(error instanceof ApiError)) {
    formError.value = 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
    return
  }

  for (const [field, message] of Object.entries(error.fields)) {
    if (field === 'email' || field === 'password') {
      // Backend messages are English; render the Persian text for the known field instead.
      errors[field] = fieldErrorLabel(field, message)
    }
  }

  formError.value = loginMessage(error)
}

function canAccessRedirect(signedIn: AuthUser, path: string): boolean {
  if (path.startsWith('/admin')) {
    return signedIn.roles.includes('admin')
  }
  if (path.startsWith('/owner')) {
    return signedIn.roles.includes('salon_owner')
  }
  return true
}

async function routeSignedInUser(signedIn: AuthUser): Promise<boolean> {
  // Administrators always land on their panel, even when a customer-focused redirect is present.
  if (signedIn.roles.includes('admin')) {
    await router.push({ name: 'admin-dashboard' })
    return true
  }
  const redirectTarget = safeRedirect(route.query.redirect, '')
  if (redirectTarget && canAccessRedirect(signedIn, redirectTarget)) {
    await router.push(redirectTarget)
    return true
  }
  if (signedIn.roles.includes('salon_owner')) {
    await router.push({ name: 'owner-bookings' })
    return true
  }
  if (signedIn.roles.includes('customer')) {
    await router.push({ name: 'customer-bookings' })
    return true
  }
  return false
}

async function submit(): Promise<void> {
  formError.value = ''

  if (!validate()) {
    triggerShake()
    await focusFirstInvalid()
    return
  }

  submitting.value = true
  try {
    const signedIn = await authApi.login({
      email: form.email.trim().toLowerCase(),
      password: form.password,
    })

    auth?.setUser(signedIn)

    if (await routeSignedInUser(signedIn)) {
      return
    }

    user.value = signedIn
  } catch (error) {
    applyError(error)
    triggerShake()
    await focusFirstInvalid()
  } finally {
    submitting.value = false
  }
}

async function signOut(): Promise<void> {
  if (signingOut.value) return
  signingOut.value = true
  formError.value = ''
  try {
    if (auth) {
      await auth.logout()
    } else if (typeof authApi.logout === 'function') {
      await authApi.logout()
    }
    // Only clear local state after the server confirms the revocation. On a network failure the
    // user stays signed in and can try again.
    user.value = null
    form.password = ''
  } catch (error) {
    formError.value =
      error instanceof ApiError && error.code === 'NETWORK_ERROR'
        ? 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
        : 'خروج از حساب ناموفق بود. لطفاً دوباره تلاش کنید.'
  } finally {
    signingOut.value = false
  }
}

onMounted(async () => {
  if (!auth) {
    pageLoading.value = false
    return
  }
  try {
    await auth.ensureLoaded()
    if (auth.user) {
      if (await routeSignedInUser(auth.user)) {
        return
      }
      user.value = auth.user
    }
  } finally {
    pageLoading.value = false
  }
})
</script>

<template>
  <main class="login-page">
    <div class="login-scrim" aria-hidden="true"></div>

    <section class="login-stage">
      <div class="login-card">
        <header class="brand-block">
          <RouterLink class="brand" to="/">BeautyBook</RouterLink>
          <span class="brand-rule" aria-hidden="true"></span>
          <p class="eyebrow">خوش آمدید</p>
          <h1>ورود به بیوتی‌بوک</h1>
          <p class="subtitle">
            با همان ایمیل و رمزی وارد شوید که ثبت‌نام کردید. حساب‌های مشتری و سالن‌داران تأییدشده
            می‌توانند وارد شوند.
          </p>
        </header>

        <section
          v-if="pageLoading"
          class="login-skeleton"
          role="status"
          aria-busy="true"
          aria-label="در حال آماده‌سازی فرم ورود"
        >
          <span class="visually-hidden">در حال بررسی وضعیت نشست…</span>
          <div class="sk-field">
            <span class="sk-bar sk-label"></span>
            <span class="sk-bar sk-input"></span>
          </div>
          <div class="sk-field">
            <span class="sk-bar sk-label"></span>
            <span class="sk-bar sk-input"></span>
          </div>
          <span class="sk-bar sk-btn"></span>
          <span class="sk-bar sk-note"></span>
        </section>

        <section v-else-if="user" class="success" role="status" aria-live="polite">
          <span class="success-icon" aria-hidden="true">✓</span>
          <h2>خوش آمدید، {{ firstName }}.</h2>
          <p>
            شما با <strong dir="ltr">{{ user.email }}</strong> وارد شده‌اید.
          </p>

          <dl class="status-list">
            <div>
              <dt>نقش‌ها</dt>
              <dd>{{ roleLabels(user.roles) }}</dd>
            </div>
            <div>
              <dt>وضعیت</dt>
              <dd>{{ statusLabel(user.status) }}</dd>
            </div>
          </dl>

          <p v-if="formError" class="form-alert" role="alert">{{ formError }}</p>

          <p class="success-note">داشبورد حساب در مرحلهٔ بعدی فرانت‌اند اضافه می‌شود.</p>
          <button
            class="logout-btn"
            type="button"
            :disabled="signingOut"
            @click="signOut"
          >
            {{ signingOut ? 'در حال خروج…' : 'خروج از حساب' }}
          </button>
        </section>

        <template v-else>
          <Transition name="alert-pop">
            <div v-if="formError" class="form-alert" role="alert">
              <span class="alert-icon" aria-hidden="true">!</span>
              <span>{{ formError }}</span>
            </div>
          </Transition>

          <form
            ref="formElement"
            class="form"
            :class="{ 'form--shake': shakeForm }"
            novalidate
            :aria-busy="submitting"
            @animationend="shakeForm = false"
            @submit.prevent="submit"
          >
            <div class="field" :class="{ 'field--invalid': errors.email }">
              <label for="email">ایمیل</label>
              <input
                id="email"
                v-model="form.email"
                type="email"
                dir="ltr"
                autocomplete="email"
                placeholder="ایمیل خود را وارد کنید"
                required
                :aria-invalid="errors.email ? 'true' : undefined"
                :aria-describedby="errors.email ? 'email-error' : undefined"
              />
              <Transition name="error-slide">
                <p v-if="errors.email" id="email-error" class="field-error">{{ errors.email }}</p>
              </Transition>
            </div>

            <div class="field" :class="{ 'field--invalid': errors.password }">
              <label for="password">رمز عبور</label>
              <div class="password-wrap">
                <input
                  id="password"
                  v-model="form.password"
                  :type="showPassword ? 'text' : 'password'"
                  dir="ltr"
                  autocomplete="current-password"
                  placeholder="رمز عبور خود را وارد کنید"
                  required
                  :aria-invalid="errors.password ? 'true' : undefined"
                  :aria-describedby="errors.password ? 'password-error' : undefined"
                />
                <button
                  type="button"
                  class="toggle-password"
                  :aria-label="showPassword ? 'پنهان کردن رمز عبور' : 'نمایش رمز عبور'"
                  :aria-pressed="showPassword"
                  @click="showPassword = !showPassword"
                >
                  <svg v-if="showPassword" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M17.94 17.94A10.94 10.94 0 0 1 12 20c-7 0-11-8-11-8a21.8 21.8 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a21.8 21.8 0 0 1-2.16 3.19M1 1l22 22M14.12 14.12a3 3 0 1 1-4.24-4.24" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                </button>
              </div>
              <Transition name="error-slide">
                <p v-if="errors.password" id="password-error" class="field-error">
                  {{ errors.password }}
                </p>
              </Transition>
            </div>

            <button class="submit" type="submit" :disabled="submitting">
              <span v-if="submitting" class="spinner" aria-hidden="true"></span>
              {{ submitting ? 'در حال ورود…' : 'ورود' }}
            </button>

            <p class="account-note">
              درخواست‌های سالن‌داری که در انتظار تأیید هستند، تا زمان تأیید مدیر نمی‌توانند وارد
              شوند.
            </p>
          </form>
        </template>

        <footer v-if="!pageLoading && !user" class="card-footer">
          <span>تازه به بیوتی‌بوک آمده‌اید؟</span>
          <RouterLink class="footer-link" to="/register">ساخت حساب مشتری</RouterLink>
        </footer>
      </div>
    </section>
  </main>
</template>

<style scoped>
.login-page {
  --gold-bright: #f7e7a8;
  --gold: #d9b45a;
  --gold-deep: #a97f1c;
  --gold-soft: #f3dfa2;
  --ink: #0b0608;
  --cream: #f7efe3;

  position: relative;
  display: grid;
  min-height: 100vh;
  place-items: center;
  overflow-x: hidden;
  padding: clamp(1.25rem, 4vw, 3rem);
  isolation: isolate;
  background-color: var(--ink);
  background-image: url('../../../assets/login-bg.jpg');
  background-position: center;
  background-size: cover;
}

.login-scrim {
  position: absolute;
  inset: 0;
  z-index: 0;
  background:
    radial-gradient(115% 85% at 18% 12%, rgb(122 18 36 / 46%) 0%, transparent 58%),
    radial-gradient(90% 75% at 88% 88%, rgb(201 162 51 / 22%) 0%, transparent 62%),
    linear-gradient(158deg, rgb(8 4 6 / 84%) 0%, rgb(8 4 6 / 52%) 46%, rgb(18 5 9 / 88%) 100%);
  pointer-events: none;
}

.login-stage {
  position: relative;
  z-index: 1;
  display: grid;
  width: 100%;
  place-items: center;
}

.login-card {
  position: relative;
  width: min(100%, 27.5rem);
  padding: clamp(1.75rem, 4vw, 2.75rem);
  color: var(--cream);
  background: rgb(255 255 255 / 10%);
  border: 1px solid rgb(243 223 162 / 22%);
  border-radius: 1.75rem;
  box-shadow:
    0 34px 90px rgb(0 0 0 / 55%),
    0 2px 0 rgb(255 255 255 / 8%) inset,
    0 0 0 1px rgb(0 0 0 / 18%);
  backdrop-filter: blur(22px) saturate(135%);
  -webkit-backdrop-filter: blur(22px) saturate(135%);
  animation: card-in 750ms cubic-bezier(0.22, 1, 0.36, 1) both;
}

.login-card::before {
  position: absolute;
  top: -1px;
  inset-inline: 3.5rem;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--gold-soft), transparent);
  content: '';
  opacity: 0.85;
}

.brand-block {
  text-align: center;
}

.brand {
  display: inline-block;
  color: var(--gold-soft);
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.32em;
  text-decoration: none;
  text-transform: uppercase;
  text-shadow: 0 0 18px rgb(243 223 162 / 35%);
  border-radius: 0.35rem;
}

.brand:focus-visible,
.footer-link:focus-visible,
.submit:focus-visible,
.toggle-password:focus-visible,
.logout-btn:focus-visible {
  outline: 2px solid var(--gold-soft);
  outline-offset: 2px;
  box-shadow: none;
}

.brand-rule {
  display: block;
  width: 3rem;
  height: 1px;
  margin: 1rem auto 1.15rem;
  background: linear-gradient(90deg, transparent, rgb(243 223 162 / 70%), transparent);
}

.eyebrow {
  margin: 0 0 0.35rem;
  color: rgb(243 223 162 / 78%);
  font-size: 0.85rem;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.login-card h1 {
  margin: 0 0 0.7rem;
  color: var(--gold-soft);
  font-size: clamp(1.75rem, 4.6vw, 2.15rem);
  font-weight: 800;
  line-height: 1.35;
  text-shadow: 0 2px 22px rgb(212 175 55 / 35%);
}

.subtitle {
  margin: 0;
  color: rgb(247 239 227 / 72%);
  font-size: 0.92rem;
  line-height: 1.9;
}

/* Skeleton Loader */
.login-skeleton {
  display: grid;
  gap: 1.15rem;
  margin-top: 1.75rem;
}

.sk-field {
  display: grid;
  gap: 0.5rem;
}

.sk-bar {
  display: block;
  border-radius: 0.85rem;
  background: linear-gradient(
    90deg,
    rgb(243 223 162 / 8%) 25%,
    rgb(243 223 162 / 22%) 50%,
    rgb(243 223 162 / 8%) 75%
  );
  background-size: 200% 100%;
  animation: glass-shimmer 1.4s ease-in-out infinite;
}

.sk-label {
  width: 4.5rem;
  height: 0.85rem;
  border-radius: 0.4rem;
}

.sk-input {
  width: 100%;
  height: 3.15rem;
}

.sk-btn {
  width: 100%;
  height: 3.3rem;
  margin-top: 0.3rem;
  border-radius: 0.9rem;
}

.sk-note {
  width: 76%;
  height: 0.75rem;
  margin-inline: auto;
  border-radius: 0.4rem;
}

.form {
  display: grid;
  gap: 1.15rem;
  margin-top: 1.75rem;
}

.form--shake {
  animation: gentle-shake 360ms cubic-bezier(0.36, 0.07, 0.19, 0.97) both;
}

.field {
  display: grid;
  gap: 0.45rem;
}

.field label {
  color: #e8cf94;
  font-size: 0.9rem;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.password-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.field input {
  width: 100%;
  min-height: 3.15rem;
  padding: 0.85rem 1rem;
  color: #fdf8f0;
  background: rgb(10 6 8 / 38%);
  border: 1px solid rgb(243 223 162 / 28%);
  border-radius: 0.85rem;
  transition:
    background 200ms ease,
    border-color 200ms ease,
    box-shadow 200ms ease;
}

.password-wrap input {
  padding-inline-end: 2.85rem;
}

.field input::placeholder {
  color: #f7efe3;
  opacity: 0.6;
}

.field input:hover {
  border-color: rgb(243 223 162 / 48%);
}

.field input:focus {
  outline: none;
  background: rgb(10 6 8 / 52%);
  border-color: var(--gold-soft);
  box-shadow:
    0 0 0 3px rgb(217 180 90 / 26%),
    0 0 24px rgb(217 180 90 / 22%);
}

.field input:focus-visible {
  outline: 2px solid var(--gold-soft);
  outline-offset: 2px;
}

.toggle-password {
  position: absolute;
  inset-inline-end: 0.5rem;
  display: grid;
  width: 2.2rem;
  height: 2.2rem;
  place-items: center;
  padding: 0;
  color: rgb(243 223 162 / 78%);
  background: transparent;
  border: 0;
  border-radius: 0.55rem;
  cursor: pointer;
  transition:
    color 150ms ease,
    background 150ms ease;
}

.toggle-password:hover {
  color: var(--gold-bright);
  background: rgb(243 223 162 / 14%);
}

.toggle-password svg {
  width: 1.15rem;
  height: 1.15rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.field--invalid input {
  border-color: rgb(255 142 142 / 75%);
}

.field--invalid input:focus {
  box-shadow:
    0 0 0 3px rgb(179 38 30 / 22%),
    0 0 22px rgb(179 38 30 / 25%);
}

.field-error {
  margin: 0;
  color: #ffb4b4;
  font-size: 0.78rem;
  font-weight: 600;
}

.form-alert {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  padding: 0.85rem 1rem;
  margin-top: 1.5rem;
  color: #ffdada;
  background: rgb(128 20 34 / 42%);
  border: 1px solid rgb(255 142 142 / 42%);
  border-radius: 0.85rem;
  font-size: 0.85rem;
  line-height: 1.85;
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}

.success .form-alert {
  margin-top: 0;
  text-align: start;
}

.alert-icon {
  display: grid;
  flex: 0 0 auto;
  width: 1.3rem;
  height: 1.3rem;
  margin-top: 0.2rem;
  place-items: center;
  color: #520a14;
  background: #ffb4b4;
  border-radius: 50%;
  font-size: 0.75rem;
  font-weight: 900;
}

/* Smooth error transitions */
.alert-pop-enter-active,
.alert-pop-leave-active,
.error-slide-enter-active,
.error-slide-leave-active {
  transition:
    opacity 220ms ease,
    transform 220ms ease;
}

.alert-pop-enter-from,
.alert-pop-leave-to,
.error-slide-enter-from,
.error-slide-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.submit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.6rem;
  width: 100%;
  min-height: 3.3rem;
  margin-top: 0.3rem;
  padding: 0.9rem 1.25rem;
  color: #1b1206;
  background: linear-gradient(135deg, var(--gold-bright) 0%, #e6c96f 34%, #c9a233 66%, var(--gold-deep) 100%);
  border: 1px solid rgb(255 240 190 / 55%);
  border-radius: 0.9rem;
  box-shadow:
    0 14px 34px rgb(201 162 51 / 32%),
    0 1px 0 rgb(255 255 255 / 60%) inset;
  font-size: 1.05rem;
  font-weight: 800;
  letter-spacing: 0.01em;
  white-space: nowrap;
  cursor: pointer;
  transition:
    filter 220ms ease,
    transform 220ms ease,
    box-shadow 260ms ease;
}

.submit:hover:not(:disabled) {
  transform: translateY(-2px);
  filter: brightness(1.06);
  box-shadow:
    0 0 0 1px rgb(255 240 190 / 55%),
    0 18px 44px rgb(201 162 51 / 48%),
    0 0 34px rgb(243 223 162 / 48%);
}

.submit:active:not(:disabled) {
  transform: translateY(0);
}

.submit:disabled {
  cursor: wait;
  opacity: 0.65;
  box-shadow: none;
}

.account-note {
  margin: 0;
  color: rgb(247 239 227 / 55%);
  font-size: 0.76rem;
  line-height: 1.85;
  text-align: center;
}

.card-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  padding-top: 1.25rem;
  margin-top: 1.75rem;
  color: rgb(247 239 227 / 65%);
  border-top: 1px solid rgb(243 223 162 / 16%);
  font-size: 0.85rem;
}

.footer-link {
  color: var(--gold-soft);
  border-bottom: 1px solid rgb(243 223 162 / 35%);
  font-weight: 700;
  text-decoration: none;
  transition:
    border-color 200ms ease,
    color 200ms ease;
}

.footer-link:hover {
  color: #fff4d2;
  border-color: #fff4d2;
}

.spinner {
  width: 1rem;
  height: 1rem;
  border: 2px solid rgb(27 18 6 / 28%);
  border-top-color: #1b1206;
  border-radius: 999px;
  animation: spin 700ms linear infinite;
}

.success {
  margin-top: 1.75rem;
  text-align: center;
}

.success h2 {
  margin-bottom: 0.5rem;
  color: var(--gold-soft);
  font-size: 1.35rem;
}

.success p {
  color: rgb(247 239 227 / 72%);
  font-size: 0.88rem;
  line-height: 1.85;
}

.success-icon {
  display: grid;
  width: 3rem;
  height: 3rem;
  margin: 0 auto 1rem;
  place-items: center;
  color: #1b1206;
  background: linear-gradient(135deg, var(--gold-bright), var(--gold-deep));
  border-radius: 999px;
  box-shadow: 0 0 26px rgb(201 162 51 / 45%);
  font-size: 1.3rem;
  font-weight: 800;
}

.status-list {
  display: grid;
  gap: 0.6rem;
  padding: 1rem;
  margin: 1.25rem 0;
  text-align: start;
  background: rgb(255 255 255 / 7%);
  border: 1px solid rgb(243 223 162 / 18%);
  border-radius: 0.9rem;
}

.status-list div {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
}

.status-list dt {
  color: rgb(247 239 227 / 62%);
  font-size: 0.85rem;
}

.status-list dd {
  margin: 0;
  color: var(--cream);
  font-weight: 700;
}

.success-note {
  margin: 0 0 1.15rem !important;
}

.logout-btn {
  display: inline-flex;
  min-height: 2.6rem;
  align-items: center;
  justify-content: center;
  padding: 0.55rem 1.25rem;
  color: var(--gold-soft);
  background: rgb(255 255 255 / 8%);
  border: 1px solid rgb(243 223 162 / 32%);
  border-radius: 0.75rem;
  font-size: 0.88rem;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background 160ms ease,
    border-color 160ms ease;
}

.logout-btn:hover:not(:disabled) {
  background: rgb(243 223 162 / 16%);
  border-color: var(--gold-soft);
}

.logout-btn:disabled {
  opacity: 0.65;
  cursor: wait;
}

@keyframes card-in {
  from {
    opacity: 0;
    transform: translateY(28px) scale(0.98);
    filter: blur(6px);
  }

  to {
    opacity: 1;
    transform: none;
    filter: blur(0);
  }
}

@keyframes glass-shimmer {
  0% {
    background-position: 200% 0;
  }

  100% {
    background-position: -200% 0;
  }
}

@keyframes gentle-shake {
  0%,
  100% {
    transform: translateX(0);
  }

  20%,
  60% {
    transform: translateX(-5px);
  }

  40%,
  80% {
    transform: translateX(5px);
  }
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 480px) {
  .login-card {
    padding: 1.6rem 1.25rem;
    border-radius: 1.35rem;
  }

  .login-card::before {
    inset-inline: 2.5rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .login-card,
  .sk-bar,
  .form--shake {
    animation: none;
  }

  .submit,
  .alert-pop-enter-active,
  .alert-pop-leave-active,
  .error-slide-enter-active,
  .error-slide-leave-active {
    transition: none;
  }

  .spinner {
    animation-duration: 1600ms;
  }
}
</style>
