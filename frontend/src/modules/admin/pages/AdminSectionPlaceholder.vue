<script setup lang="ts">
import AdminLayout from '@/modules/admin/components/AdminLayout.vue'

defineProps<{
  title: string
  description: string
}>()
</script>

<template>
  <AdminLayout eyebrow="پنل مدیریت" :title="title" :subtitle="description">
    <section class="placeholder">
      <span class="icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <path d="M12 8v5M12 16h.01M10.3 3.6 1.9 18a2 2 0 0 0 1.7 3h16.8a2 2 0 0 0 1.7-3L13.7 3.6a2 2 0 0 0-3.4 0Z" />
        </svg>
      </span>
      <h2>این بخش به‌زودی فعال می‌شود</h2>
      <p>
        زیرساخت این صفحه آماده است، اما قابلیت آن هنوز در برنامهٔ توسعه پیاده‌سازی نشده است. تا آن
        زمان می‌توانید از داشبورد و مدیریت کاربران استفاده کنید.
      </p>
    </section>
  </AdminLayout>
</template>

<style scoped>
.placeholder {
  max-width: 34rem;
  padding: var(--space-6);
  background: var(--color-surface);
  border: 1px solid rgb(36 26 31 / 6%);
  border-radius: var(--radius-lg);
  box-shadow: 0 14px 32px rgb(36 26 31 / 9%);
  text-align: center;
}

.icon {
  display: grid;
  width: 3rem;
  height: 3rem;
  margin: 0 auto var(--space-4);
  place-items: center;
  color: #c98a3c;
  background: #fdf1e0;
  border-radius: 999px;
}

.icon svg {
  width: 1.5rem;
  height: 1.5rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

h2 {
  margin-bottom: var(--space-2);
  font-size: var(--text-lg);
}

p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  line-height: 1.9;
}
</style>
