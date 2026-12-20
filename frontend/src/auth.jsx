import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'

const Ctx = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [settings, setSettings] = useState(null)
  const [ready, setReady] = useState(false)

  const loadSettings = useCallback(() => api.get('/settings').then(setSettings).catch(() => {}), [])

  useEffect(() => {
    if (!getToken()) return setReady(true)
    api.get('/me').then((u) => { setUser(u); return loadSettings() }).catch(() => setToken(null)).finally(() => setReady(true))
  }, [loadSettings])

  useEffect(() => {
    const out = () => setUser(null)
    window.addEventListener('apple-logout', out)
    return () => window.removeEventListener('apple-logout', out)
  }, [])

  const login = async (username, password) => {
    const r = await api.post('/login', { username, password })
    setToken(r.token)
    setUser(r.user)
    await loadSettings()
  }
  const logout = () => { setToken(null); setUser(null) }

  const isVat = settings?.tax_mode === 'vat' // false = PAN-only business: no VAT anywhere
  return <Ctx.Provider value={{ user, settings, isVat, ready, login, logout, reloadSettings: loadSettings }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
