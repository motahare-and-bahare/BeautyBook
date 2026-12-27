/**
 * The signed-in user, shared by the router guard and the screens.
 *
 * The session itself lives in an HttpOnly cookie, so the only client state is the user the
 * server returns from `GET /auth/me`. Roles are re-read from the backend on every load; the
 * frontend never decides what the server would allow.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { authApi, type AuthUser } from '@/services/api/auth'
import { ApiError, clearCsrfToken } from '@/services/api/client'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthUser | null>(null)
  const loaded = ref(false)

  const isAuthenticated = computed(() => user.value !== null)
  const roles = computed(() => user.value?.roles ?? [])

  let pending: Promise<void> | null = null

  async function fetchCurrentUser(): Promise<void> {
    try {
      user.value = await authApi.me()
    } catch {
      // A missing or rejected session means "not signed in"; the guard sends the user to login.
      user.value = null
    }
  }

  /** Load the current user once per page load, even if several callers ask at once. */
  async function ensureLoaded(): Promise<void> {
    if (loaded.value) {
      return
    }
    pending ??= fetchCurrentUser().finally(() => {
      loaded.value = true
      pending = null
    })
    return pending
  }

  /** Alias preserved for callers and tests expecting idempotent load(). */
  async function load(): Promise<void> {
    return ensureLoaded()
  }

  /** Explicitly re-fetch the current user from `/auth/me`. */
  async function reload(): Promise<void> {
    loaded.value = false
    pending = null
    return ensureLoaded()
  }

  function hasRole(role: string): boolean {
    return user.value?.roles.includes(role) ?? false
  }

  function setUser(next: AuthUser | null): void {
    user.value = next
    loaded.value = true
  }

  /**
   * Revoke the session on the server, then clear local state.
   *
   * If the request fails the error is re-thrown and the user stays signed in, so a transient
   * network problem never pretends the session is gone. A 401 means the session is already
   * expired or revoked, so local state is cleared safely in that case.
   */
  async function logout(): Promise<void> {
    try {
      await authApi.logout()
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401) {
        throw error
      }
    }
    clearCsrfToken()
    user.value = null
    loaded.value = true
    pending = null
  }

  return {
    user,
    loaded,
    isAuthenticated,
    roles,
    load,
    reload,
    ensureLoaded,
    hasRole,
    setUser,
    logout,
  }
})
