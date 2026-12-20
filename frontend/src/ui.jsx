import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { state } from './format'
import { useT } from './i18n'
import ne from './ne'

// ---------------------------------------------------------------- icons (Feather-style, 24px grid)
const PATHS = {
  dashboard: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
  pos: 'M6 2h12v20l-3-2-3 2-3-2-3 2zM9 7h6M9 11h6M9 15h4',
  kitchen: 'M12 2c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 1-9z',
  rooms: 'M2 18v-7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v7M2 18h20M2 21v-3M22 21v-3M6 9V6a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v3',
  inventory: 'M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8',
  reports: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  logout: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9',
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  x: 'M18 6L6 18M6 6l12 12',
  print: 'M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 14h12v8H6z',
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3',
  check: 'M20 6L9 17l-5-5',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  alert: 'M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z',
  download: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3',
  trash: 'M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6',
  edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
  chevron: 'M9 18l6-6-6-6',
  key: 'M21 2l-2 2m-7.6 7.6a5.5 5.5 0 1 1-7.8 7.8 5.5 5.5 0 0 1 7.8-7.8zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3',
}
export function Icon({ name, className = 'ico' }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name] || ''} />
    </svg>
  )
}

export function Logo({ size = 34 }) {
  return (
    <svg className="logo" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <path d="M32 18c-8-6-22-2-22 14 0 14 9 26 16 26 3 0 4-1.5 6-1.5s3 1.5 6 1.5c7 0 16-12 16-26 0-16-14-20-22-14z" fill="#d12f3a" />
      <path d="M32 18c0-7 4-13 11-14 0 7-4 13-11 14z" fill="#16794c" />
    </svg>
  )
}

// ---------------------------------------------------------------- toast
const ToastCtx = createContext(() => {})
export function ToastProvider({ children }) {
  const [list, setList] = useState([])
  const push = useCallback((msg, bad = false) => {
    const id = Math.random()
    setList((l) => [...l, { id, msg, bad }])
    setTimeout(() => setList((l) => l.filter((x) => x.id !== id)), bad ? 5000 : 2600)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status">
        {list.map((x) => (
          <div key={x.id} className={'toast' + (x.bad ? ' bad' : '')}>{x.msg}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

/** run(async () => api.post(...), 'Saved') -> result, or undefined after showing the error. */
export function useRun() {
  const toast = useToast()
  const { t } = useT()
  return useCallback(async (fn, ok) => {
    try {
      const r = await fn()
      if (ok) toast(t(ok))
      return r ?? true
    } catch (e) {
      toast(e.message, true)
      return undefined
    }
  }, [toast, t])
}

// ---------------------------------------------------------------- data loading
export function useLoad(fn, deps = [], every = 0) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const fnRef = useRef(fn)
  fnRef.current = fn
  const reload = useCallback(async (silent) => {
    if (!silent) setState((s) => ({ ...s, loading: true }))
    try {
      const data = await fnRef.current()
      setState({ data, error: null, loading: false })
    } catch (e) {
      setState((s) => ({ data: s.data, error: e.message, loading: false }))
    }
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload(false) }, deps)
  useEffect(() => {
    if (!every) return
    const id = setInterval(() => !document.hidden && reload(true), every)
    return () => clearInterval(id)
  }, [every, reload])
  return { ...state, reload }
}

// ---------------------------------------------------------------- building blocks
export function Modal({ title, onClose, children, footer, wide, locked }) {
  useEffect(() => {
    if (locked) return
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="backdrop" onMouseDown={(e) => !locked && e.target === e.currentTarget && onClose()}>
      <div className={'modal' + (wide ? ' wide' : '')} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          {!locked && <button className="btn ghost icon sm" onClick={onClose} aria-label="Close"><Icon name="x" /></button>}
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

/** Form row. `required` adds a red * to the label (the form's Save button stays disabled until it is filled in). */
export function Req() {
  const { t } = useT()
  return <span className="req" title={t('Required')} aria-label={t('Required')}> *</span>
}

export function Field({ label, children, hint, required }) {
  const { t } = useT()
  return (
    <div className="field">
      {label && <label>{t(label)}{required && <Req />}</label>}
      {children}
      {hint && <span className="tiny muted">{t(hint)}</span>}
    </div>
  )
}

/** Controlled input bound to an object: <In form={f} set={setF} k="name" /> */
export function In({ form, set, k, type = 'text', ...rest }) {
  const isNum = type === 'number'
  return (
    <input
      type={type}
      value={form[k] ?? ''}
      inputMode={isNum ? 'decimal' : undefined}
      onChange={(e) => set({ ...form, [k]: isNum ? (e.target.value === '' ? '' : Number(e.target.value)) : e.target.value })}
      {...rest}
    />
  )
}

export function Loading() {
  const { t } = useT()
  return <div className="empty">{t('Loading…')}</div>
}
export function ErrorBox({ error, retry }) {
  const { t } = useT()
  return (
    <div className="alert bad">
      {error} {retry && <button className="btn sm" onClick={() => retry()}>{t('Try again')}</button>}
    </div>
  )
}

export function Badge({ kind = '', children }) {
  return <span className={'badge ' + kind}>{children}</span>
}

/** Tab bar. `help` = { tabKey: 'one-line explanation' } shown under the bar for the open tab. */
export function Tabs({ tabs, value, onChange, help }) {
  const { t } = useT()
  return (
    <>
      <div className="tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={value === k} className={'tab' + (value === k ? ' active' : '')} onClick={() => onChange(k)}>
            {t(label)}
          </button>
        ))}
      </div>
      {help?.[value] && <p className="tab-help">{t(help[value])}</p>}
    </>
  )
}

export function Stat({ k, v, s, hero, onClick }) {
  const { t } = useT()
  const Tag = onClick ? 'button' : 'div'
  return (
    <Tag className={'stat' + (hero ? ' hero' : '')} onClick={onClick} style={onClick ? { textAlign: 'left', font: 'inherit' } : undefined}>
      <div className="k">{t(k)}</div>
      <div className="v">{v}</div>
      {s && <div className="s">{s}</div>}
    </Tag>
  )
}

export function Search({ value, onChange, placeholder = 'Search' }) {
  const { t } = useT()
  return <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={t(placeholder)} aria-label={t(placeholder)} />
}

export const nameOf = (obj, lang) => (lang === 'ne' && obj.name_ne ? obj.name_ne : obj.name)
/** A room's type in the current language (rooms carry `type` and `type_ne`). */
export const roomType = (r, lang, t) => (lang === 'ne' && r.type_ne ? r.type_ne : t(r.type))

export const METHODS = [
  ['cash', 'Cash'],
  ['esewa', 'eSewa'],
  ['khalti', 'Khalti'],
  ['fonepay', 'Fonepay QR'],
  ['card', 'Card'],
  ['bank', 'Bank'],
]
export const methodLabel = (m) => {
  const label = (METHODS.find((x) => x[0] === m) || [m, m])[1]
  return state.lang === 'ne' && ne[label] ? ne[label] : label
}
