<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <main class="not-found">
    <section class="card" role="region" aria-label="صفحه پیدا نشد">
      <p class="code">۴۰۴</p>
      <h1>این صفحه پیدا نشد</h1>
      <p class="text">
        نشانی واردشده وجود ندارد یا جابه‌جا شده است. می‌توانید به صفحهٔ ورود یا پنل کاربری برگردید.
      </p>
      <div class="actions">
        <RouterLink class="link" to="/login">بازگشت به صفحهٔ ورود</RouterLink>
      </div>
    </section>
  </main>
</template>

<style scoped>
.not-found {
  display: grid;
  min-height: 100vh;
  padding: var(--space-5);
  place-items: center;
  background: var(--color-bg);
}

.card {
  width: min(100%, 30rem);
  padding: clamp(1.5rem, 4vw, 2.5rem);
  text-align: center;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
}

.code {
  margin: 0 0 var(--space-2);
  color: var(--color-primary);
  font-size: var(--text-3xl);
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

h1 {
  margin: 0 0 var(--space-3);
  font-size: var(--text-xl);
}

.text {
  margin: 0 0 var(--space-5);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  line-height: 1.9;
}

.actions {
  display: flex;
  justify-content: center;
}

.link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.75rem;
  padding: 0.65rem var(--space-5);
  color: #fff;
  background: var(--color-primary);
  border-radius: var(--radius-md);
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
}
</style>
