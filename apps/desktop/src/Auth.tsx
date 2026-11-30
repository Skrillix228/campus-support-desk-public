import { useState, type FormEvent } from 'react'
import { errorText, request } from './api'

export type Credentials = { username: string; password: string }

export function Brand() {
  return <div className="brand"><span aria-hidden="true">U</span> UniDesk</div>
}

export default function Auth({ notice, onLogin }: {
  notice: string; onLogin: (credentials: Credentials) => Promise<void>
}) {
  const [register, setRegister] = useState(false)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    const username = String(fields.get('username')).trim()
    const password = String(fields.get('password'))
    setMessage('')
    setError('')
    if (!username) { setError('Enter your username.'); return }
    if (register && (!/\p{Ll}/u.test(password) || !/\p{Lu}/u.test(password) || !/\p{Nd}/u.test(password))) {
      setError('Use upper and lower case letters and a digit in your password.')
      return
    }
    setWorking(true)
    try {
      if (register) {
        await request('/api/auth/register', {
          method: 'POST', body: { username, password, email: String(fields.get('email')).trim() },
        })
        setMessage('Account created. Sign in to get started.')
        setRegister(false)
      } else {
        await onLogin({ username, password })
      }
    } catch (error) {
      setError(errorText(error))
    } finally {
      const input = form.elements.namedItem('password')
      if (input instanceof HTMLInputElement) input.value = ''
      setWorking(false)
    }
  }

  return <main className="access">
    <aside className="access-brand">
      <Brand />
      <div className="intro">
        <h1>Campus<br /> Support Desk</h1>
        <p>Send a request to campus support and follow the conversation in one place.</p>
      </div>
    </aside>
    <section className="access-main" aria-labelledby="access-heading">
      <div className="access-card">
        <h2 id="access-heading">{register ? 'Create an account' : 'Sign in'}</h2>
        <p className="muted">{register ? 'Register for a student account.' : 'Enter your UniDesk credentials.'}</p>
        {(message || notice) && <p className="notice" role="status">{message || notice}</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <form key={String(register)} onSubmit={submit}>
          <label>Username<input name="username" autoComplete="username" required maxLength={64}
            pattern={register ? '[A-Za-z0-9][A-Za-z0-9_.\\-]{2,63}' : undefined}
            title="3–64 letters, digits, dots, underscores or hyphens. Start with a letter or digit." /></label>
          {register && <label>Email<input name="email" type="email" autoComplete="email" required maxLength={254} /></label>}
          <label>Password<input name="password" type="password" required minLength={register ? 12 : 1} maxLength={128}
            aria-describedby={register ? 'password-help' : undefined}
            autoComplete={register ? 'new-password' : 'current-password'} /></label>
          {register && <small id="password-help" className="muted">12–128 characters, with upper and lower case letters and a digit.</small>}
          <button className="primary full" disabled={working}>{working ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
        </form>
        <p className="switch">{register ? 'Already registered?' : 'New to UniDesk?'}{' '}
          <button type="button" className="text-button" disabled={working} onClick={() => {
            setRegister(!register); setError(''); setMessage('')
          }}>{register ? 'Back to sign in' : 'Create a student account'}</button>
        </p>
      </div>
    </section>
  </main>
}
