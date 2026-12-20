import { useState } from 'react'
import { useAuth } from '../auth'
import { useT } from '../i18n'
import { Logo, Req } from '../ui'

export default function Login() {
  const { login } = useAuth()
  const { t, lang, setLang } = useT()
  const [f, setF] = useState({ username: '', password: '' })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try { await login(f.username.trim(), f.password) } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <div className="login">
      <form className="card form" onSubmit={submit}>
        <div className="center col" style={{ alignItems: 'center', gap: 6 }}>
          <Logo size={64} />
          <h1>Apple Hotel &amp; Restaurant</h1>
          <div className="muted">{t('Sign in to continue')}</div>
        </div>
        <div className="field">
          <label>{t('Username')}<Req /></label>
          <input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} autoCapitalize="none" autoCorrect="off" autoComplete="username" autoFocus />
        </div>
        <div className="field">
          <label>{t('Password')}<Req /></label>
          <input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="current-password" />
        </div>
        {err && <div className="alert bad">{err}</div>}
        <button className="btn primary lg block" disabled={busy || !f.username || !f.password}>{busy ? '…' : t('Log in')}</button>
        <div className="center">
          <div className="langtoggle">
            <button type="button" className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>English</button>
            <button type="button" className={lang === 'ne' ? 'on' : ''} onClick={() => setLang('ne')}>नेपाली</button>
          </div>
        </div>
      </form>
    </div>
  )
}
