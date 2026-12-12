<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import Chart from 'chart.js/auto'

import AdminLayout from '@/modules/admin/components/AdminLayout.vue'
import { roleLabel } from '@/modules/auth/labels'
import { adminApi, type AdminDashboard } from '@/services/api/admin'
import { ApiError } from '@/services/api/client'

const dashboard = ref<AdminDashboard | null>(null)
const loading = ref(false)
const failed = ref(false)
const errorText = ref('')

const growthCanvas = ref<HTMLCanvasElement | null>(null)
const roleCanvas = ref<HTMLCanvasElement | null>(null)
let growthChart: Chart | null = null
let roleChart: Chart | null = null

const numberFormatter = new Intl.NumberFormat('fa-IR')
const monthFormatter = new Intl.DateTimeFormat('fa-IR', { month: 'long' })

const ROLE_COLORS: Record<string, string> = {
  customer: '#a63d63',
  salon_owner: '#c98a3c',
  admin: '#3f6fb5',
}

const ICONS: Record<string, string> = {
  users:
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  scissors:
    'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12',
  layers: 'M12 2 2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5',
  ticket:
    'M3 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2zM13 5v2M13 11v2M13 17v2',
}

const cards = computed(() => {
  const stats = dashboard.value?.stats
  return [
    {
      key: 'active-users',
      label: 'کاربران فعال',
      value: stats?.active_users ?? 0,
      note: 'حساب‌هایی با وضعیت فعال',
      icon: 'users',
      accent: '#a63d63',
      soft: '#fbe9f0',
    },
    {
      key: 'pending-owners',
      label: 'صاحبان سالن در انتظار تأیید',
      value: stats?.pending_salon_owners ?? 0,
      note: 'درخواست‌های بررسی‌نشده',
      icon: 'scissors',
      accent: '#c98a3c',
      soft: '#fdf1e0',
      actionTo: '/admin/users',
      actionLabel: 'مشاهده کاربران',
    },
    {
      key: 'active-services',
      label: 'خدمات فعال',
      value: stats?.active_services ?? 0,
      note: 'ماژول خدمات هنوز پیاده‌سازی نشده است',
      icon: 'layers',
      accent: '#2f7d63',
      soft: '#e6f4ee',
    },
    {
      key: 'open-tickets',
      label: 'تیکت‌های باز',
      value: stats?.open_tickets ?? 0,
      note: 'ماژول پشتیبانی هنوز پیاده‌سازی نشده است',
      icon: 'ticket',
      accent: '#3f6fb5',
      soft: '#e8effa',
    },
  ]
})

function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

function monthLabel(value: string): string {
  const [year, month] = value.split('-').map(Number)
  if (!year || !month) {
    return value
  }
  return monthFormatter.format(new Date(Date.UTC(year, month - 1, 1)))
}

function destroyCharts(): void {
  growthChart?.destroy()
  roleChart?.destroy()
  growthChart = null
  roleChart = null
}

function renderCharts(data: AdminDashboard): void {
  destroyCharts()

  if (growthCanvas.value) {
    growthChart = new Chart(growthCanvas.value, {
      type: 'line',
      data: {
        labels: data.user_growth.map((point) => monthLabel(point.month)),
        datasets: [
          {
            label: 'ثبت‌نام',
            data: data.user_growth.map((point) => point.count),
            borderColor: '#a63d63',
            backgroundColor: 'rgba(166, 61, 99, 0.12)',
            pointBackgroundColor: '#a63d63',
            pointBorderColor: '#ffffff',
            pointBorderWidth: 2,
            pointRadius: 4,
            borderWidth: 3,
            fill: true,
            tension: 0.35,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        locale: 'fa-IR',
        plugins: {
          legend: { display: false },
          tooltip: { rtl: true, textDirection: 'rtl' },
        },
        scales: {
          x: {
            reverse: true,
            grid: { display: false },
            ticks: { font: { family: 'Vazirmatn, Tahoma, sans-serif' } },
          },
          y: {
            beginAtZero: true,
            ticks: {
              precision: 0,
              font: { family: 'Vazirmatn, Tahoma, sans-serif' },
            },
            grid: { color: 'rgba(36, 26, 31, 0.07)' },
          },
        },
      },
    })
  }

  if (roleCanvas.value) {
    roleChart = new Chart(roleCanvas.value, {
      type: 'doughnut',
      data: {
        labels: data.role_breakdown.map((item) => roleLabel(item.role)),
        datasets: [
          {
            data: data.role_breakdown.map((item) => item.count),
            backgroundColor: data.role_breakdown.map(
              (item) => ROLE_COLORS[item.role] ?? '#8d7b84',
            ),
            borderColor: '#ffffff',
            borderWidth: 3,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '68%',
        locale: 'fa-IR',
        plugins: {
          legend: {
            position: 'bottom',
            rtl: true,
            labels: {
              boxWidth: 10,
              usePointStyle: true,
              pointStyle: 'circle',
              padding: 14,
              font: { family: 'Vazirmatn, Tahoma, sans-serif', size: 12 },
            },
          },
          tooltip: { rtl: true, textDirection: 'rtl' },
        },
      },
    })
  }
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'FORBIDDEN') {
      return 'دسترسی به داشبورد فقط برای مدیران مجاز است.'
    }
    if (error.code === 'UNAUTHENTICATED') {
      return 'نشست شما معتبر نیست. دوباره وارد شوید.'
    }
    return 'دریافت آمار داشبورد ناموفق بود. دوباره تلاش کنید.'
  }
  return 'ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید و دوباره تلاش کنید.'
}

async function load(): Promise<void> {
  loading.value = true
  failed.value = false
  errorText.value = ''
  try {
    dashboard.value = await adminApi.getDashboard()
    await nextTick()
    renderCharts(dashboard.value)
  } catch (error) {
    failed.value = true
    errorText.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

onMounted(load)
onBeforeUnmount(destroyCharts)
</script>

<template>
  <AdminLayout
    eyebrow="پنل مدیریت"
    title="داشبورد"
    subtitle="نمای کلی حساب‌ها و روند رشد کاربران بیوتی‌بوک. همهٔ اعداد مستقیماً از دیتابیس خوانده می‌شوند."
  >
    <div v-if="loading" class="skeleton-wrap" role="status" aria-busy="true">
      <p class="visually-hidden">در حال دریافت آمار داشبورد…</p>
      <div class="stats-grid" aria-hidden="true">
        <div v-for="i in 4" :key="i" class="skeleton-card">
          <div class="skeleton-line skeleton-icon"></div>
          <div class="skeleton-line skeleton-short"></div>
          <div class="skeleton-line skeleton-num"></div>
          <div class="skeleton-line skeleton-mid"></div>
        </div>
      </div>
      <div class="charts-grid" aria-hidden="true">
        <div class="skeleton-panel"></div>
        <div class="skeleton-panel"></div>
      </div>
    </div>

    <div v-else-if="failed" class="alert" role="alert">
      <p>{{ errorText }}</p>
      <button class="retry" type="button" @click="load">تلاش دوباره</button>
    </div>

    <template v-else>
      <div class="toolbar">
        <button class="refresh-btn" type="button" :disabled="loading" @click="load">
          به‌روزرسانی آمار
        </button>
      </div>

      <section class="stats-grid" aria-label="آمار کلی">
        <article
          v-for="card in cards"
          :key="card.key"
          class="stat-card"
          :style="{ '--accent': card.accent, '--accent-soft': card.soft }"
        >
          <span class="stat-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24"><path :d="ICONS[card.icon]" /></svg>
          </span>
          <p class="stat-label">{{ card.label }}</p>
          <p class="stat-value">{{ formatNumber(card.value) }}</p>
          <div class="stat-foot">
            <p class="stat-note">{{ card.note }}</p>
            <RouterLink v-if="card.actionTo" class="card-link" :to="card.actionTo">
              {{ card.actionLabel }}
            </RouterLink>
          </div>
        </article>
      </section>

      <section class="charts-grid" aria-label="نمودارها">
        <article class="panel">
          <div class="panel-head">
            <div>
              <h2>روند رشد کاربران</h2>
              <p class="panel-note">تعداد ثبت‌نام‌های جدید در شش ماه اخیر</p>
            </div>
          </div>
          <div class="chart-body">
            <canvas ref="growthCanvas" role="img" aria-label="نمودار خطی رشد کاربران"></canvas>
          </div>
        </article>

        <article class="panel">
          <div class="panel-head">
            <div>
              <h2>وضعیت نقش کاربران</h2>
              <p class="panel-note">سهم هر نقش از کل حساب‌ها</p>
            </div>
          </div>
          <div class="chart-body">
            <canvas ref="roleCanvas" role="img" aria-label="نمودار دایره‌ای نقش کاربران"></canvas>
          </div>
        </article>
      </section>
    </template>
  </AdminLayout>
</template>

<style scoped>
.toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: var(--space-3);
}

.refresh-btn {
  padding: 0.45rem var(--space-3);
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

.refresh-btn:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.refresh-btn:disabled {
  opacity: 0.65;
  cursor: wait;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
}

.stat-card {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid rgb(36 26 31 / 8%);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}

.stat-card::after {
  position: absolute;
  inset-inline-start: 0;
  inset-block-start: 0;
  width: 100%;
  height: 4px;
  background: var(--accent);
  content: '';
}

.stat-icon {
  display: grid;
  width: 2.75rem;
  height: 2.75rem;
  margin-bottom: var(--space-4);
  place-items: center;
  color: var(--accent);
  background: var(--accent-soft);
  border-radius: 0.9rem;
}

.stat-icon svg {
  width: 1.35rem;
  height: 1.35rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.stat-label {
  margin: 0 0 var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  font-weight: 600;
  line-height: 1.7;
}

.stat-value {
  margin: 0 0 var(--space-2);
  font-size: var(--text-3xl);
  font-weight: 800;
  line-height: 1.15;
  font-variant-numeric: tabular-nums;
}

.stat-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  margin-top: auto;
}

.stat-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  line-height: 1.7;
}

.card-link {
  color: var(--color-primary-strong);
  font-size: var(--text-xs);
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
}

.card-link:hover {
  text-decoration: underline;
}

.charts-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
  gap: var(--space-4);
  margin-top: var(--space-4);
}

.panel {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid rgb(36 26 31 / 8%);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.panel-head h2 {
  margin: 0 0 var(--space-1);
  font-size: var(--text-lg);
}

.panel-note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.chart-body {
  position: relative;
  height: 280px;
}

.skeleton-wrap {
  display: grid;
  gap: var(--space-4);
}

.skeleton-card,
.skeleton-panel {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid rgb(36 26 31 / 8%);
  border-radius: var(--radius-lg);
}

.skeleton-panel {
  min-height: 340px;
  background: linear-gradient(90deg, #fff 25%, #f4ebee 50%, #fff 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s ease-in-out infinite;
}

.skeleton-line {
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, #f1e6ea 25%, #e7d9de 50%, #f1e6ea 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s ease-in-out infinite;
}

.skeleton-icon {
  width: 2.75rem;
  height: 2.75rem;
  margin-bottom: var(--space-4);
  border-radius: 0.9rem;
}

.skeleton-short {
  width: 55%;
  height: 0.9rem;
  margin-bottom: var(--space-3);
}

.skeleton-num {
  width: 35%;
  height: 2.1rem;
  margin-bottom: var(--space-3);
}

.skeleton-mid {
  width: 78%;
  height: 0.75rem;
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

.retry {
  padding: 0.6rem var(--space-4);
  color: #fff;
  background: var(--color-primary);
  border: 0;
  border-radius: var(--radius-md);
  font-family: inherit;
  font-weight: 700;
  cursor: pointer;
}

@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

@media (max-width: 1100px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .charts-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 520px) {
  .stats-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (prefers-reduced-motion: reduce) {
  .skeleton-line,
  .skeleton-panel {
    animation: none;
  }
}
</style>
