import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { addDays, adDate, bsDate, bsMonthName, bsMonthStart, downloadCSV, money, num, qty, todayISO } from '../format'
import { useT } from '../i18n'
import { Badge, ErrorBox, Icon, Loading, Stat, Tabs, methodLabel, useLoad } from '../ui'

export default function Reports() {
  const { t } = useT()
  const { isVat } = useAuth()
  const [tab, setTab] = useState('sales')
  const [range, setRange] = useState({ from: todayISO(), to: todayISO() })
  const set = (from, to) => setRange({ from, to })
  const today = todayISO()

  return (
    <>
      <div className="page-head"><h1>{t('Reports')}</h1></div>
      <div className="card mb">
        <div className="chips mb">
          <button className="chip" onClick={() => set(today, today)}>{t('Today')}</button>
          <button className="chip" onClick={() => set(addDays(today, -1), addDays(today, -1))}>{t('Yesterday')}</button>
          <button className="chip" onClick={() => set(addDays(today, -6), today)}>{t('Last 7 days')}</button>
          <button className="chip" onClick={() => set(bsMonthStart(), today)}>{t('This month')} ({bsMonthName()})</button>
        </div>
        <div className="row">
          <div className="field"><label>{t('From')}</label><input type="date" value={range.from} max={range.to} onChange={(e) => e.target.value && set(e.target.value, range.to)} /></div>
          <div className="field"><label>{t('To')}</label><input type="date" value={range.to} min={range.from} onChange={(e) => e.target.value && set(range.from, e.target.value)} /></div>
          <div className="muted small" style={{ alignSelf: 'flex-end', paddingBottom: 12 }}>{bsDate(range.from)} → {bsDate(range.to)}</div>
        </div>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[['sales', 'Sales summary'], ['vat', isVat ? 'VAT / sales register' : 'Sales register'], ['stock', 'Stock report']]}
        help={{
          sales: 'Sales totals for the dates you choose, split into restaurant and rooms, with the best-selling items.',
          vat: isVat ? 'Every bill with its taxable amount and VAT, one line per bill. Use it when filing VAT.' : 'Every bill, one line per bill, with the service charge and total.',
          stock: 'For each item in the chosen dates: how much was bought, used and wasted, what is left, and its value.',
        }} />
      {tab === 'sales' && <Sales range={range} />}
      {tab === 'vat' && <VatBook range={range} />}
      {tab === 'stock' && <StockReport range={range} />}
    </>
  )
}

const q = (r) => `date_from=${r.from}&date_to=${r.to}`

function Sales({ range }) {
  const { t } = useT()
  const { isVat } = useAuth()
  const { data: d, error, loading, reload } = useLoad(() => api.get('/reports/sales?' + q(range)), [range.from, range.to])
  if (loading && !d) return <Loading />
  if (!d) return <ErrorBox error={error} retry={reload} />
  const tot = d.totals
  const exportCsv = () => downloadCSV(`sales-${d.from}-${d.to}.csv`, [
    ['Date (AD)', 'Date (BS)', 'Bills', 'Restaurant', 'Rooms', 'Service charge', ...(isVat ? ['VAT'] : []), 'Total'],
    ...d.days.map((x) => [x.date, bsDate(x.date), x.bills, x.restaurant, x.rooms, x.service_charge, ...(isVat ? [x.vat] : []), x.total]),
    ['Total', '', tot.bills, tot.restaurant, tot.rooms, tot.service_charge, ...(isVat ? [tot.vat] : []), tot.total],
  ])
  const maxCat = Math.max(...d.by_category.map((c) => c.amount), 1)
  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="stats">
        <Stat hero k="Total sales" v={money(tot.total, { round: true })} s={`${num(tot.bills)} ${t(tot.bills === 1 ? 'bill' : 'bills')}`} />
        <Stat k="Restaurant" v={money(tot.restaurant, { round: true })} />
        <Stat k="Rooms" v={money(tot.rooms, { round: true })} />
        {isVat
          ? <Stat k="VAT collected" v={money(tot.vat, { round: true })} s={`${t('Service charge')}: ${money(tot.service_charge, { round: true })}`} />
          : <Stat k="Service charge collected" v={money(tot.service_charge, { round: true })} />}
      </div>
      <div className="row"><span className="spacer" /><button className="btn" onClick={exportCsv}><Icon name="download" /> {t('Download Excel (CSV)')}</button></div>

      <div className="card flush table-wrap">
        <table className="table">
          <thead><tr><th>{t('Date')}</th><th className="right">{t('Bills')}</th><th className="right">{t('Restaurant')}</th><th className="right">{t('Rooms')}</th>{isVat && <th className="right hide-sm">{t('VAT')}</th>}<th className="right">{t('Total')}</th></tr></thead>
          <tbody>{d.days.map((x) => (
            <tr key={x.date}><td className="nowrap">{bsDate(x.date)} <span className="tiny muted">{adDate(x.date)}</span></td><td className="right num">{num(x.bills)}</td>
              <td className="right num">{num(x.restaurant, 2)}</td><td className="right num">{num(x.rooms, 2)}</td>{isVat && <td className="right num hide-sm">{num(x.vat, 2)}</td>}<td className="right num bold">{num(x.total, 2)}</td></tr>))}</tbody>
          <tfoot><tr><td>{t('Total')}</td><td className="right num">{num(tot.bills)}</td><td className="right num">{num(tot.restaurant, 2)}</td><td className="right num">{num(tot.rooms, 2)}</td>{isVat && <td className="right num hide-sm">{num(tot.vat, 2)}</td>}<td className="right num">{num(tot.total, 2)}</td></tr></tfoot>
        </table>
      </div>

      <div className="grid2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 340px), 1fr))' }}>
        <section className="card">
          <h2 className="mb">{t('Money received by method')}</h2>
          {d.by_method.length === 0 && <div className="empty">{t('No payments')}</div>}
          {d.by_method.map((m) => <div className="list-row" key={m.method}><b>{methodLabel(m.method)}</b><span className="muted small">{num(m.count)}×</span><span className="spacer" /><span className="num">{money(m.amount)}</span></div>)}
        </section>
        <section className="card">
          <h2 className="mb">{t('Restaurant sales by category')}</h2>
          {d.by_category.length === 0 && <div className="empty">{t('No sales')}</div>}
          {d.by_category.map((c) => (
            <div className="hbar" key={c.category}><span>{c.category}</span><div className="track"><div className="fill" style={{ width: (c.amount / maxCat) * 100 + '%' }} /></div><span className="num small">{money(c.amount, { round: true })}</span></div>
          ))}
          <div className="tiny muted mt">{t(isVat ? 'Item sales before discount, service charge and VAT.' : 'Item sales before discount and service charge.')}</div>
        </section>
      </div>

      <section className="card flush table-wrap">
        <div style={{ padding: '14px 16px 0' }}><h2>{t('Most sold items')}</h2></div>
        <table className="table">
          <thead><tr><th>{t('Item')}</th><th className="right">{t('Qty')}</th><th className="right">{t('Amount')}</th></tr></thead>
          <tbody>{d.top_items.map((i) => <tr key={i.name}><td>{i.name}</td><td className="right num">{num(i.qty)}</td><td className="right num">{money(i.amount, { round: true })}</td></tr>)}
            {d.top_items.length === 0 && <tr><td colSpan="3" className="empty">{t('No sales')}</td></tr>}</tbody>
        </table>
      </section>
    </div>
  )
}

function VatBook({ range }) {
  const { t } = useT()
  const { isVat } = useAuth()
  const { data, error, loading, reload } = useLoad(() => api.get('/reports/sales-book?' + q(range)), [range.from, range.to])
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  const sum = (k) => data.reduce((a, r) => a + r[k], 0)
  const exportCsv = () => downloadCSV(`sales-register-${range.from}-${range.to}.csv`, [
    ['Bill no', 'Date (AD)', 'Date (BS)', 'Type', 'Customer', 'Customer PAN', 'Sales', 'Discount', 'Service charge', ...(isVat ? ['Taxable amount', 'VAT'] : []), 'Total'],
    ...data.map((r) => [r.bill_no, r.date.slice(0, 10), bsDate(r.date), r.type, r.customer, r.pan, r.sales, r.discount, r.service_charge, ...(isVat ? [r.taxable, r.vat] : []), r.total]),
    ['Total', '', '', '', '', '', sum('sales'), sum('discount'), sum('service_charge'), ...(isVat ? [sum('taxable'), sum('vat')] : []), sum('total')],
  ])
  return (
    <div className="col">
      {isVat && <div className="alert">{t('Room bills show room charges only. Restaurant bills charged to a room are listed on their own, so nothing is counted twice.')}</div>}
      <div className="row"><span className="spacer" /><button className="btn" onClick={exportCsv}><Icon name="download" /> {t('Download Excel (CSV)')}</button></div>
      <div className="card flush table-wrap">
        <table className="table">
          <thead><tr><th>{t('Bill no.')}</th><th>{t('Date')}</th><th>{t('Type')}</th><th>{t('Customer')}</th><th className="right">{t('Sales')}</th><th className="right">{t('Service charge')}</th>{isVat && <><th className="right">{t('Taxable')}</th><th className="right">{t('VAT')}</th></>}<th className="right">{t('Total')}</th></tr></thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.bill_no}><td className="nowrap">{r.bill_no}</td><td className="nowrap">{bsDate(r.date)}</td><td>{t(r.type)}{r.charged_to_room && <> <Badge kind="info">{t('Room')}</Badge></>}</td>
                <td>{r.customer}{r.pan && <div className="tiny muted">PAN {r.pan}</div>}</td>
                <td className="right num">{num(r.sales, 2)}</td><td className="right num">{num(r.service_charge, 2)}</td>{isVat && <><td className="right num">{num(r.taxable, 2)}</td><td className="right num">{num(r.vat, 2)}</td></>}<td className="right num bold">{num(r.total, 2)}</td></tr>
            ))}
            {data.length === 0 && <tr><td colSpan={isVat ? 9 : 7} className="empty">{t('No bills in this period')}</td></tr>}
          </tbody>
          <tfoot><tr><td colSpan="4">{t('Total')}</td>{['sales', 'service_charge', ...(isVat ? ['taxable', 'vat'] : []), 'total'].map((k) => <td key={k} className="right num">{num(sum(k), 2)}</td>)}</tr></tfoot>
        </table>
      </div>
    </div>
  )
}

function StockReport({ range }) {
  const { t } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/reports/stock?' + q(range)), [range.from, range.to])
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  const exportCsv = () => downloadCSV(`stock-${range.from}-${range.to}.csv`, [
    ['Item', 'Category', 'Unit', 'In stock', 'Cost', 'Value', 'Bought', 'Used', 'Wasted', 'Adjusted'],
    ...data.items.map((i) => [i.name, i.category, i.unit, i.stock, i.cost, i.value, i.purchased, i.used, i.wasted, i.adjusted]),
  ])
  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="stats">
        <Stat hero k="Stock value now" v={money(data.total_value, { round: true })} />
        <Stat k="Waste in period" v={money(data.waste_value, { round: true })} s={t('at cost')} />
      </div>
      <div className="row"><span className="spacer" /><button className="btn" onClick={exportCsv}><Icon name="download" /> {t('Download Excel (CSV)')}</button></div>
      <div className="card flush table-wrap">
        <table className="table">
          <thead><tr><th>{t('Item')}</th><th className="right">{t('Bought')}</th><th className="right">{t('Used')}</th><th className="right">{t('Wasted')}</th><th className="right">{t('In stock')}</th><th className="right hide-sm">{t('Value')}</th></tr></thead>
          <tbody>{data.items.map((i) => (
            <tr key={i.id}><td>{i.name} <span className="tiny muted">{i.unit}</span></td><td className="right num">{qty(i.purchased)}</td><td className="right num">{qty(i.used)}</td>
              <td className="right num" style={i.wasted > 0 ? { color: 'var(--red)' } : undefined}>{qty(i.wasted)}</td><td className="right num bold">{qty(i.stock)}</td><td className="right num hide-sm">{money(i.value, { round: true })}</td></tr>))}</tbody>
        </table>
      </div>
    </div>
  )
}
