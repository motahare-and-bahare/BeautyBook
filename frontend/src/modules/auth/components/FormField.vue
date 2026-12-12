<script setup lang="ts">
import { computed, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    id: string
    label: string
    type?: string
    autocomplete?: string
    error?: string
    hint?: string
    required?: boolean
    placeholder?: string
    /**
     * Text direction of the input content. Latin data such as email addresses and passwords
     * stays left to right even when the surrounding page is right to left.
     */
    dir?: 'ltr' | 'rtl' | 'auto'
  }>(),
  {
    type: 'text',
    required: false,
  },
)

const model = defineModel<string>({ required: true })
const showPassword = ref(false)

const isPassword = computed(() => props.type === 'password')
const resolvedType = computed(() =>
  isPassword.value ? (showPassword.value ? 'text' : 'password') : props.type,
)

const describedBy = computed(() => {
  const ids: string[] = []
  if (props.hint && !props.error) {
    ids.push(`${props.id}-hint`)
  }
  if (props.error) {
    ids.push(`${props.id}-error`)
  }
  return ids.length > 0 ? ids.join(' ') : undefined
})
</script>

<template>
  <div class="field" :class="{ 'field--invalid': error }">
    <label :for="id">{{ label }}</label>
    <div class="input-wrap" :class="{ 'input-wrap--password': isPassword }">
      <input
        :id="id"
        v-model="model"
        :type="resolvedType"
        :dir="dir"
        :placeholder="placeholder"
        :autocomplete="autocomplete"
        :required="required"
        :aria-invalid="error ? 'true' : undefined"
        :aria-describedby="describedBy"
      />
      <button
        v-if="isPassword"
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
    <p v-if="hint && !error" :id="`${id}-hint`" class="field-hint">{{ hint }}</p>
    <p v-if="error" :id="`${id}-error`" class="field-error">{{ error }}</p>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: var(--space-2);
}

label {
  color: var(--color-text);
  font-size: var(--text-sm);
  font-weight: 700;
}

.input-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

input {
  width: 100%;
  min-height: 2.9rem;
  padding: 0.7rem var(--space-3);
  color: var(--color-text);
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  transition:
    border-color 120ms ease,
    box-shadow 120ms ease;
}

.input-wrap--password input {
  padding-inline-end: 2.75rem;
}

input::placeholder {
  color: #999;
  opacity: 1;
}

input:hover {
  border-color: #cfb6c0;
}

input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgb(166 61 99 / 16%);
}

.toggle-password {
  position: absolute;
  inset-inline-end: 0.4rem;
  display: grid;
  width: 2.15rem;
  height: 2.15rem;
  place-items: center;
  padding: 0;
  color: var(--color-text-muted);
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition:
    color 140ms ease,
    background 140ms ease;
}

.toggle-password:hover {
  color: var(--color-primary-strong);
  background: rgb(166 61 99 / 10%);
}

.toggle-password:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.toggle-password svg {
  width: 1.1rem;
  height: 1.1rem;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.field--invalid input {
  border-color: var(--color-danger);
}

.field--invalid input:focus {
  box-shadow: 0 0 0 3px rgb(179 38 30 / 14%);
}

.field-hint,
.field-error {
  margin: 0;
  font-size: var(--text-xs);
}

.field-hint {
  color: var(--color-text-muted);
}

.field-error {
  color: var(--color-danger);
  font-weight: 600;
}
</style>
