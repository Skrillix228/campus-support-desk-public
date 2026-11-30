import { useCallback, useState } from 'react'
import Auth, { type Credentials } from './Auth'
import Dashboard from './Dashboard'
import { ApiError, request, type User } from './api'

export default function App() {
  const [session, setSession] = useState<{ token: string; user: User } | null>(null)
  const [notice, setNotice] = useState('')
  const expire = useCallback(() => {
    setNotice('Your session is no longer active. Sign in again.')
    setSession(null)
  }, [])

  async function login(credentials: Credentials) {
    const { access_token: token } = await request<{ access_token: string }>('/api/auth/login', {
      method: 'POST', body: credentials,
    })
    try {
      const user = await request<User>('/api/auth/me', { token })
      setNotice('')
      setSession({ user, token })
    } catch (error) {
      await request('/api/auth/logout', { method: 'POST', token }).catch(() => undefined)
      throw error
    }
  }

  if (!session) return <Auth notice={notice} onLogin={login} />
  return <Dashboard user={session.user} token={session.token} onExpired={expire} onLogout={async () => {
    try {
      await request('/api/auth/logout', { method: 'POST', token: session.token })
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error
    }
    setNotice('You have signed out.')
    setSession(null)
  }} />
}
