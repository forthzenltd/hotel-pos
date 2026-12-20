// Pick one value from a managed list by tapping a chip, or create a new one on the spot ("+ New").
import { useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { Req, useRun } from '../ui'

export default function ChipPicker({ label, options, value, onChange, endpoint, onCreated, placeholder, extra, required }) {
  const { t, lang } = useT()
  const run = useRun()
  const [adding, setAdding] = useState(false)
  const [f, setF] = useState({ name: '', name_ne: '' })

  const add = async () => {
    if (!f.name.trim()) return
    const m = await run(() => api.post(endpoint, { ...f, ...(extra || {}) }), 'Saved')  // extra: e.g. the rate typed so far
    if (m && m !== true) {
      await onCreated()
      onChange(m.name)
      setAdding(false)
      setF({ name: '', name_ne: '' })
    }
  }
  const onEnter = (e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }

  return (
    <div className="field">
      <label>{t(label)}{required && <Req />}</label>
      <div className="chips wrap" role="radiogroup" aria-label={t(label)}>
        {options.map((o) => (
          <button key={o.id} type="button" role="radio" aria-checked={value === o.name} className={'chip' + (value === o.name ? ' active' : '')} onClick={() => onChange(o.name)}>
            {lang === 'ne' && o.name_ne ? o.name_ne : o.name}
          </button>
        ))}
        {!adding && <button type="button" className="chip dashed" onClick={() => setAdding(true)}>＋ {t('New')}</button>}
      </div>
      {adding && (
        <div className="addrow">
          <input autoFocus value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} onKeyDown={onEnter} placeholder={t(placeholder)} />
          <input value={f.name_ne} onChange={(e) => setF({ ...f, name_ne: e.target.value })} onKeyDown={onEnter} placeholder={t('In Nepali (optional)')} />
          <div className="row tight">
            <button type="button" className="btn primary sm" disabled={!f.name.trim()} onClick={add}>{t('Add')}</button>
            <button type="button" className="btn sm" onClick={() => setAdding(false)}>{t('Cancel')}</button>
          </div>
        </div>
      )}
    </div>
  )
}
