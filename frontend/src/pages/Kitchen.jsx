import { useState } from 'react'
import { api } from '../api'
import { minutesAgo, num, timeStr } from '../format'
import { useT } from '../i18n'
import { Badge, ErrorBox, Loading, useLoad, useRun } from '../ui'

const NEXT = { new: ['preparing', 'Start'], preparing: ['ready', 'Ready'], ready: ['served', 'Served'] }

export default function Kitchen() {
  const { t, lang } = useT()
  const run = useRun()
  const [station, setStation] = useState('')
  const { data, error, loading, reload } = useLoad(() => api.get('/kitchen' + (station ? '?station=' + station : '')), [station], 6000)

  const move = async (it) => {
    const [status] = NEXT[it.status]
    if (await run(() => api.post(`/kitchen/items/${it.id}`, { status }))) reload(true)
  }

  return (
    <>
      <div className="page-head">
        <h1>{t('Kitchen')}</h1>
        <div className="chips">
          {[['', 'All'], ['kitchen', 'Kitchen'], ['bar', 'Bar']].map(([k, l]) => (
            <button key={k} className={'chip' + (station === k ? ' active' : '')} onClick={() => setStation(k)}>{t(l)}</button>
          ))}
        </div>
        <span className="spacer" /><span className="muted small">{t('Updates automatically')}</span>
      </div>
      <p className="tab-help">{t('Orders sent from the Restaurant screen appear here. Tap the button on an item to move it: start preparing, then ready, then served. A ticket waiting more than 12 minutes gets an orange edge, more than 25 minutes a red one. Bar = drinks (set per category in Settings → Menu).')}</p>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox error={error} retry={reload} />}
      {data && data.length === 0 && <div className="empty card">✓ {t('No orders waiting')}</div>}
      <div className="tickets">
        {data?.map((tk) => {
          const mins = minutesAgo(tk.sent_at)
          return (
            <section key={`${tk.order_id}-${tk.kot_no}`} className={'ticket' + (mins >= 25 ? ' vlate' : mins >= 12 ? ' late' : '')}>
              <div className="ticket-head">
                <h2>{tk.table}</h2>
                <span className="small muted">KOT {num(tk.kot_no)} · {timeStr(tk.sent_at)} · <b>{num(mins)} {t('min')}</b></span>
              </div>
              {tk.items.map((it) => (
                <div key={it.id} className={'ticket-item' + (it.status === 'ready' ? ' ready' : '')}>
                  <span className="q num">{num(it.qty)}×</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="bold">{lang === 'ne' && it.name_ne ? it.name_ne : it.name}</div>
                    {it.note && <div className="small" style={{ color: 'var(--red)' }}>{it.note}</div>}
                    {it.station === 'bar' && <Badge kind="info">{t('Bar')}</Badge>}
                  </div>
                  <button className={'btn sm' + (it.status === 'new' ? ' primary' : it.status === 'preparing' ? ' soft' : '')} onClick={() => move(it)}>
                    {t(NEXT[it.status][1])}
                  </button>
                </div>
              ))}
            </section>
          )
        })}
      </div>
    </>
  )
}
