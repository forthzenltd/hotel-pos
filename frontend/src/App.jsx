import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { AuthProvider, useAuth } from './auth'
import { bsDate, adDate, nowNPT, timeStr } from './format'
import { useT } from './i18n'
import { Field, Icon, Loading, Logo, Modal, useRun } from './ui'
import Dashboard from './pages/Dashboard'
import Inventory from './pages/Inventory'
import Kitchen from './pages/Kitchen'
import Login from './pages/Login'
import Pos from './pages/Pos'
import Reports from './pages/Reports'
import Rooms from './pages/Rooms'
import Settings from './pages/Settings'
import Salary from './pages/Salary'

// [module, path, label, page, short label for the phone's bottom bar]
const NAV = [
  ['dashboard', '/dashboard', 'Dashboard', Dashboard, 'Home'],
  ['pos', '/pos', 'Restaurant', Pos, 'POS'],
  ['kitchen', '/kitchen', 'Kitchen', Kitchen, 'Kitchen'],
  ['rooms', '/rooms', 'Rooms', Rooms, 'Rooms'],
  ['inventory', '/stock', 'Stock', Inventory, 'Stock'],
  ['reports', '/reports', 'Reports', Reports, 'Reports'],
  ['payroll', '/Salary', 'Salary', Salary, 'Salary'],
  ['settings', '/settings', 'Settings', Settings, 'Settings'],
]
const ICON = { dashboard: 'dashboard', pos: 'pos', kitchen: 'kitchen', rooms: 'rooms', inventory: 'inventory', reports: 'reports', settings: 'settings' }

function Clock() {
  const [n, setN] = useState(nowNPT())
  useEffect(() => { const id = setInterval(() => setN(nowNPT()), 20000); return () => clearInterval(id) }, [])
  return (
    <div className="date">
      <div className="bold">{bsDate(n)}</div>
      <div><span className="ad">{adDate(n)} · </span>{timeStr(n)}</div>
    </div>
  )
}

function Account({ onClose }) {
  const { user, logout } = useAuth()
  const { t } = useT()
  const run = useRun()
  const [f, setF] = useState({ old: '', new: '' })
  const save = async () => { if (await run(() => api.post('/me/password', f), 'Password changed')) onClose() }
  return (
    <Modal title={user.name} onClose={onClose} footer={<>
      <button className="btn" onClick={logout}><Icon name="logout" /> {t('Log out')}</button>
      <button className="btn primary" disabled={!f.old || f.new.length < 4} onClick={save}>{t('Change password')}</button>
    </>}>
      <div className="form">
        <div className="muted">{t('Role')}: <b>{t(user.role)}</b></div>
        <Field label="Current password" required><input type="password" value={f.old} onChange={(e) => setF({ ...f, old: e.target.value })} autoComplete="current-password" /></Field>
        <Field label="New password" hint="At least 4 characters" required><input type="password" value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} autoComplete="new-password" /></Field>
      </div>
    </Modal>
  )
}

/** Shown to the owner/manager when the web screens were updated but the server was not restarted. */
function RestartBanner() {
  const { t } = useT()
  const [need, setNeed] = useState(false)
  useEffect(() => {
    const check = () => api.get('/health').then((h) => setNeed(h.restart_needed !== false)).catch(() => {})
    check()
    const id = setInterval(check, 60000)
    return () => clearInterval(id)
  }, [])
  if (!need) return null
  return (
    <div className="alert bad" style={{ borderRadius: 0, textAlign: 'center', fontWeight: 600 }}>
      ⚠ {t('The system was updated. Close the black start.bat window on the server computer and run start.bat again.')}
    </div>
  )
}

function Shell() {
  const { user, settings } = useAuth()
  const { t, lang, setLang } = useT()
  const [account, setAccount] = useState(false)
  const items = NAV.filter(([m]) => user.modules.includes(m))
  const first = items[0]?.[1] || '/pos'
  const name = settings ? (lang === 'ne' ? settings.business_name_ne || settings.business_name : settings.business_name) : 'Apple Hotel'

  const Brand = () => <div className="brand"><Logo /><span>{name}</span></div>
  return (
    <div className="shell">
      <aside className="sidebar">
        <Brand />
        {items.map(([m, path, label]) => (
          <NavLink key={m} to={path}><Icon name={ICON[m]} /> {t(label)}</NavLink>
        ))}
      </aside>
      <div>
        {['owner', 'manager'].includes(user.role) && <RestartBanner />}
        <header className="topbar">
          <Brand />
          <div className="spacer" />
          <Clock />
          <div className="langtoggle" role="group" aria-label="Language">
            <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>EN</button>
            <button className={lang === 'ne' ? 'on' : ''} onClick={() => setLang('ne')}>नेपाली</button>
          </div>
          <button className="btn sm icon" onClick={() => setAccount(true)} aria-label={t('Account')}><Icon name="user" /></button>
        </header>
        <main className="main">
          <Routes>
            {items.map(([m, path, , Page]) => <Route key={m} path={path + '/*'} element={<Page />} />)}
            <Route path="/payroll/*" element={<Navigate to="/Salary" replace />} />
            <Route path="*" element={<Navigate to={first} replace />} />
          </Routes>
        </main>
      </div>
      <nav className="bottomnav" aria-label="Main">
        {items.map(([m, path, , , short]) => (
          <NavLink key={m} to={path}><Icon name={ICON[m]} /><span>{t(short)}</span></NavLink>
        ))}
      </nav>
      {account && <Account onClose={() => setAccount(false)} />}
    </div>
  )
}

function Gate() {
  const { user, ready } = useAuth()
  if (!ready) return <Loading />
  return user ? <Shell /> : <Login />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Gate />
      </BrowserRouter>
    </AuthProvider>
  )
}
