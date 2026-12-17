import { useState, type FormEvent } from 'react'
import { api, ApiError, type User } from '../api'

export default function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onLogin(await api.login(username, password))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Server non raggiungibile')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <form className="login-card" onSubmit={submit}>
        <div className="brand">
          VIRTUAL <span>GIRLFRIEND</span>
        </div>
        <p className="muted">Accedi per continuare la conversazione.</p>
        <label className="field">
          <span>Utente</span>
          <input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && <div className="error">{error}</div>}
        <button className="action primary" disabled={busy}>
          {busy ? 'Accesso…' : 'Entra'}
        </button>
      </form>
    </div>
  )
}
