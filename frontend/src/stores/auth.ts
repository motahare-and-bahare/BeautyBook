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

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthUser | null>(null)
  const loaded = ref(false)
  const isAuthenticated = computed(() => user.value !== null)
  /** Convenience view for layouts that only need the role list. */
  const roles = computed<string[]>(() => user.value?.roles ?? [])

  let pending: Promise<void> | null = null

  async function fetchUser(): Promise<void> {
    try {
      user.value = await authApi.me()
    } catch {
      // A missing or rejected session means "not signed in"; the guard sends the user to login.
      user.value = null
    }
  }

  /**
   * Resolve the current user once per page load.
   *
   * Concurrent callers share one request, and a completed load (successful or anonymous) is not
   * repeated. Call `reload()` when the answer may have changed.
   */
  async function load(): Promise<void> {
    if (loaded.value) {
      return
    }
    pending ??= fetchUser().finally(() => {
      loaded.value = true
      pending = null
    })
    return pending
  }

  /** Forget the cached answer and ask the server again, for example after a sign-in. */
  async function reload(): Promise<void> {
    loaded.value = false
    return load()
  }

  async function ensureLoaded(): Promise<void> {
    return load()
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
   * network problem never pretends the session is gone.
   */
  async function logout(): Promise<void> {
    await authApi.logout()
    user.value = null
    loaded.value = true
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
