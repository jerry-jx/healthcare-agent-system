import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useAuthStore } from '../stores/auth'
import type { MeResponse } from '../types'

export function useAuth() {
  const { accessToken, user, setUser, logout } = useAuthStore()
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!accessToken) {
      setLoading(false)
      return
    }
    if (user) {
      setLoading(false)
      return
    }
    api
      .get<MeResponse>('/auth/me')
      .then((res) => setUser(res.data))
      .catch(() => logout())
      .finally(() => setLoading(false))
  }, [accessToken, user, setUser, logout])

  return { isAuthenticated: !!accessToken && !!user, loading, user }
}
