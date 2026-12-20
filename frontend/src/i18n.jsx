// English text is the key. If a Nepali translation exists in ne.js it is used, otherwise English shows.
import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import { state } from './format'
import ne from './ne'

const Ctx = createContext(null)

export function LangProvider({ children }) {
  const [lang, setLangState] = useState(state.lang)
  const setLang = useCallback((l) => {
    state.lang = l
    localStorage.setItem('apple_lang', l)
    document.documentElement.lang = l
    setLangState(l)
  }, [])
  const t = useCallback((s, vars) => {
    let out = lang === 'ne' && ne[s] ? ne[s] : s
    if (vars) for (const k in vars) out = out.replace(`{${k}}`, vars[k])
    return out
  }, [lang])
  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export const useT = () => useContext(Ctx)
