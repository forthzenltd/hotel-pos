import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import StackedBars from '../components/StackedBars'
import { adDate, bsDate, money, num, qty } from '../format'
import { useT } from '../i18n'
import { useAuth } from '../auth'
import { Badge, ErrorBox, Loading, Stat, methodLabel, useLoad } from '../ui'

export default function Dashboard() {
  const { t, lang } = useT()
  const nav = useNavigate()
  const { isVat } = useAuth()
  const { data: d, error, loading, reload } = useLoad(() => api.get('/dashboard'), [], 30000)
  if (loading && !d) return <Loading />
  if (!d) return <ErrorBox error={error} retry={reload} />

  const diff = d.yesterday.total ? ((d.today.total - d.yesterday.total) / d.yesterday.total) * 100 : null
  const topMax = Math.max(...d.top_items.map((x) => x.amount), 1)
  const cashTotal = Object.values(d.collected_by_method).reduce((a, b) => a + b, 0)

  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="page-head">
        <h1>{t('Dashboard')}</h1>
        <span className="muted">{t('Updates automatically')}</span>
      </div>
      {error && <ErrorBox error={error} />}

      <div className="stats">
        <Stat hero k="Today's sales" v={money(d.today.total, { round: true })}
          s={diff == null ? t('No sales yesterday') : <>{diff >= 0 ? '▲' : '▼'} {num(Math.abs(diff), 0)}% {t('vs yesterday')}</>} />
        <Stat k="Restaurant today" v={money(d.today.restaurant, { round: true })} s={t(isVat ? 'incl. VAT & service' : 'incl. service charge')} />
        <Stat k="Rooms today" v={money(d.today.rooms, { round: true })} s={t('from check-outs')} />
        <Stat k="Rooms occupied" v={`${num(d.rooms.occupied)} / ${num(d.rooms.total)}`} s={`${num(d.rooms.occupancy_pct)}% · ${num(d.rooms.guests_in_house)} ${t('guests')}`} onClick={() => nav('/rooms')} />
        <Stat k="Open bills" v={num(d.open_orders.count)} s={money(d.open_orders.amount, { round: true })} onClick={() => nav('/pos')} />
        <Stat k="Low stock items" v={num(d.low_stock_count)} s={`${t('Stock value')}: ${money(d.stock_value, { round: true })}`} onClick={() => nav('/stock')} />
      </div>

      <div className="grid2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 420px), 1fr))' }}>
        <section className="card">
          <div className="card-head"><h2>{t('Last 7 days')}</h2></div>
          <StackedBars
            data={d.series}
            total={(x) => x.restaurant + x.rooms}
            xLabel={(x, long, compact) => (long ? `${bsDate(x.date)} · ${adDate(x.date)}` : compact ? (() => { const [d, m] = bsDate(x.date, { year: false }).split(' '); return d === '1' ? `${d} ${m}` : d })() : bsDate(x.date, { year: false }))}
            series={[{ key: 'restaurant', label: 'Restaurant', color: 'var(--series-1)' }, { key: 'rooms', label: 'Rooms', color: 'var(--series-2)' }]}
          />
        </section>

        <section className="card">
          <div className="card-head"><h2>{t('Money collected today')}</h2><span className="spacer" /><b className="num">{money(cashTotal, { round: true })}</b></div>
          {Object.keys(d.collected_by_method).length === 0 && <div className="empty">{t('No payments yet today')}</div>}
          {Object.entries(d.collected_by_method).map(([m, v]) => (
            <div className="list-row" key={m}><span className="bold">{methodLabel(m)}</span><span className="spacer" /><span className="num">{money(v, { round: true })}</span></div>
          ))}
          <div className="tiny muted mt">{t('Includes advances taken from guests.')}</div>
        </section>

        <section className="card">
          <div className="card-head"><h2>{t('Guests in house')}</h2><span className="spacer" />
            {d.rooms.departures_due > 0 && <Badge kind="warn">{num(d.rooms.departures_due)} {t('due to leave today')}</Badge>}</div>
          {d.guests.length === 0 && <div className="empty">{t('No guests in house')}</div>}
          {d.guests.map((g) => (
            <div className="list-row" key={g.id} onClick={() => nav('/rooms')} style={{ cursor: 'pointer' }}>
              <span className="badge info">{g.room}</span>
              <div style={{ minWidth: 0 }}>
                <div className="bold" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{g.guest_name}</div>
                <div className="tiny muted">{t('Leaves')} {bsDate(g.expected_checkout, { year: false })}</div>
              </div>
              <span className="spacer" />
              <span className={'num bold ' + (g.due > 0 ? '' : 'muted')}>{g.due > 0 ? money(g.due, { round: true }) : t('Paid')}</span>
            </div>
          ))}
        </section>

        <section className="card">
          <div className="card-head"><h2>{t('Best sellers (7 days)')}</h2></div>
          {d.top_items.length === 0 && <div className="empty">{t('No sales yet')}</div>}
          {d.top_items.map((it) => (
            <div className="hbar" key={it.name}>
              <span title={it.name} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{it.name}</span>
              <div className="track"><div className="fill" style={{ width: (it.amount / topMax) * 100 + '%' }} /></div>
              <span className="num small">{num(it.qty)} × · {money(it.amount, { round: true })}</span>
            </div>
          ))}
        </section>

        <section className="card">
          <div className="card-head"><h2>{t('Running low')}</h2><span className="spacer" /><button className="btn sm" onClick={() => nav('/stock')}>{t('Open stock')}</button></div>
          {d.low_stock.length === 0 && <div className="empty">✓ {t('Everything is well stocked')}</div>}
          {d.low_stock.map((i) => (
            <div className="list-row" key={i.id}>
              <span className="bold">{lang === 'ne' && i.name_ne ? i.name_ne : i.name}</span>
              <span className="spacer" />
              <Badge kind={i.stock <= 0 ? 'bad' : 'warn'}>{qty(i.stock)} {i.unit} {t('left')}</Badge>
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
