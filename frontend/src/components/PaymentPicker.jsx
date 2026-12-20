// Choose how a bill is paid: one method, or split across several. Reports rows + validity to the parent.
import { useEffect, useState } from 'react'
import { useAuth } from '../auth'
import { money } from '../format'
import { useT } from '../i18n'
import { Icon, METHODS, methodLabel } from '../ui'

export default function PaymentPicker({ total, onChange }) {
  const { t } = useT()
  const { settings } = useAuth()
  const [rows, setRows] = useState([{ method: 'cash', amount: total, reference: '' }])
  const [split, setSplit] = useState(false)

  const sum = Math.round(rows.reduce((a, r) => a + (Number(r.amount) || 0), 0) * 100) / 100
  const remaining = Math.round((total - sum) * 100) / 100
  useEffect(() => { onChange(rows.map((r) => ({ ...r, amount: Number(r.amount) })), Math.abs(remaining) < 0.01 && rows.every((r) => Number(r.amount) > 0)) }, [rows]) // eslint-disable-line
  useEffect(() => { if (!split) setRows((r) => [{ ...r[0], amount: total }]) }, [total, split])

  const upd = (i, patch) => setRows(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)))
  const hints = { esewa: settings?.esewa_id, khalti: settings?.khalti_id, fonepay: settings?.fonepay_note }

  return (
    <div className="col">
      {rows.map((r, i) => (
        <div key={i} className="col" style={{ gap: 8 }}>
          <div className="paymethods">
            {METHODS.map(([m]) => (
              <button type="button" key={m} className={`pm ${m}` + (r.method === m ? ' on' : '')} onClick={() => upd(i, { method: m })}>{methodLabel(m)}</button>
            ))}
          </div>
          {split && (
            <div className="row nowrap">
              <input type="number" inputMode="decimal" value={r.amount} onChange={(e) => upd(i, { amount: e.target.value })} aria-label={t('Amount')} />
              {rows.length > 1 && <button type="button" className="btn sm icon" onClick={() => setRows(rows.filter((_, k) => k !== i))} aria-label={t('Remove')}><Icon name="x" /></button>}
            </div>
          )}
          {r.method !== 'cash' && (
            <>
              {hints[r.method] && <div className="alert">{t('Customer pays to')}: <b>{hints[r.method]}</b></div>}
              <input placeholder={t('Transaction ID / last 4 digits (optional)')} value={r.reference} onChange={(e) => upd(i, { reference: e.target.value })} />
            </>
          )}
        </div>
      ))}
      {!split ? (
        <button type="button" className="btn sm" onClick={() => setSplit(true)}>{t('Split between payment methods')}</button>
      ) : (
        <div className="row">
          <button type="button" className="btn sm" onClick={() => setRows([...rows, { method: 'esewa', amount: Math.max(remaining, 0), reference: '' }])}><Icon name="plus" /> {t('Add method')}</button>
          <span className={remaining === 0 ? 'badge ok' : 'badge bad'}>{remaining === 0 ? '✓' : `${t('Remaining')}: ${money(remaining)}`}</span>
        </div>
      )}
    </div>
  )
}
