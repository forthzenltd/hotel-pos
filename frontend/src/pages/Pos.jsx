import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { OrderReceipt, PrintModal } from '../components/Receipt'
import { minutesAgo, money, num, qty, timeStr } from '../format'
import { useT } from '../i18n'
import { Badge, ErrorBox, Field, Icon, Loading, METHODS, Modal, Search, Tabs, methodLabel, nameOf, useLoad, useRun } from '../ui'

export default function Pos() {
  const { t } = useT()
  const [orderId, setOrderId] = useState(null)
  const [tab, setTab] = useState('tables')
  const run = useRun()

  const openTable = async (table_id) => {
    const o = await run(() => api.post('/orders', { table_id }))
    if (o?.id) setOrderId(o.id)
  }
  const openTakeaway = async () => {
    const o = await run(() => api.post('/orders', { kind: 'takeaway' }))
    if (o?.id) setOrderId(o.id)
  }

  if (orderId) return <OrderScreen orderId={orderId} onBack={() => setOrderId(null)} />
  return (
    <>
      <div className="page-head"><h1>{t('Restaurant')}</h1></div>
      <Tabs value={tab} onChange={setTab} tabs={[['tables', 'Tables'], ['takeaway', 'Takeaway & open bills'], ['today', "Today's bills"]]}
        help={{
          tables: 'Tap a table to start or continue its bill. Orange tables have an open bill (time shows how long it has been open). "Not sent" = items added but not yet sent to the kitchen.',
          takeaway: 'Start a takeaway order, or continue any bill that is still open, including table bills. Tap a bill to open it.',
          today: "Bills that are finished today: paid, added to a room bill, or cancelled. Tap a bill to view or reprint it.",
        }} />
      {tab === 'tables' && <Tables onOpen={openTable} />}
      {tab === 'takeaway' && <OpenBills onOpen={setOrderId} onNew={openTakeaway} />}
      {tab === 'today' && <TodayBills />}
    </>
  )
}

const MAX_QTY = 999
const DEVANAGARI = '०१२३४५६७८९'

// Type-in quantity box: tap, type 50, press Enter / tap away. Accepts Nepali digits too.
function QtyInput({ value, onCommit, label }) {
  const [text, setText] = useState(String(value))
  useEffect(() => { setText(String(value)) }, [value])

  const clean = (s) => s.replace(/[०-९]/g, (d) => DEVANAGARI.indexOf(d)).replace(/\D/g, '').slice(0, 3)
  const commit = () => {
    const n = parseInt(text, 10)
    if (!n || n < 1) { setText(String(value)); return }   // empty / 0 → keep old (use − or the bin to remove)
    const q = Math.min(n, MAX_QTY)
    setText(String(q))
    if (q !== value) onCommit(q)
  }
  return (
    <input
      className="qty-input num" inputMode="numeric" pattern="[0-9]*" aria-label={label}
      value={text}
      onChange={(e) => setText(clean(e.target.value))}
      onFocus={(e) => e.target.select()}
      onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') { setText(String(value)); e.currentTarget.blur() } }}
    />
  )
}

function Tables({ onOpen }) {
  const { t } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/tables'), [], 10000)
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  return (
    <div className="table-grid">
      {data.map((tb) => (
        <button key={tb.id} className={'table-card' + (tb.order ? ' busy' : '')} onClick={() => onOpen(tb.id)}>
          <div className="row nowrap" style={{ justifyContent: 'space-between' }}>
            <span className="nm">{tb.name}</span>
            {tb.order?.unsent && <Badge kind="bad">{t('Not sent')}</Badge>}
          </div>
          {tb.order ? (
            <div>
              <div className="bold num">{money(tb.order.total, { round: true })}</div>
              <div className="tiny muted">{tb.order.items > 0 ? `${num(tb.order.items)} ${t('items')}` : t('Nothing ordered yet')} · {t('open')} {num(minutesAgo(tb.order.since))} {t('min')}</div>
            </div>
          ) : <div className="tiny muted">{num(tb.seats)} {t('seats')} · {t('Free')}</div>}
        </button>
      ))}
    </div>
  )
}

function OpenBills({ onOpen, onNew }) {
  const { t } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/orders?status=open'), [], 10000)
  return (
    <div className="col">
      <button className="btn primary lg" onClick={onNew}><Icon name="plus" /> {t('New takeaway bill')}</button>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox error={error} retry={reload} />}
      {data && data.length === 0 && <div className="empty">{t('No open bills')}</div>}
      {data?.map((o) => (
        <button key={o.id} className="card row nowrap" style={{ textAlign: 'left', font: 'inherit' }} onClick={() => onOpen(o.id)}>
          <div style={{ minWidth: 0 }}>
            <b>{o.table_name ? `${t('Table')} ${o.table_name}` : t('Takeaway')}</b>
            <div className="muted small">{t('Bill')} #{o.id} · {timeStr(o.created_at)} · {num(o.items.reduce((a, i) => a + i.qty, 0))} {t('items')}</div>
          </div>
          {o.items.some((i) => i.kot_no == null) && <Badge kind="bad">{t('Not sent')}</Badge>}
          <span className="spacer" />
          <b className="num">{money(o.total, { round: true })}</b>
        </button>
      ))}
    </div>
  )
}

function TodayBills() {
  const { t } = useT()
  const { settings } = useAuth()
  const { data, error, loading, reload } = useLoad(() => api.get('/orders?status=today'), [])
  const [view, setView] = useState(null)
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  const rows = data.filter((o) => o.status !== 'open')
  return (
    <>
      <div className="card flush table-wrap">
        <table className="table">
          <thead><tr><th>{t('Bill no.')}</th><th>{t('Time')}</th><th>{t('Table')}</th><th>{t('Status')}</th><th className="right">{t('Total')}</th><th /></tr></thead>
          <tbody>
            {rows.map((o) => (
              <tr key={o.id}>
                <td className="nowrap">{o.bill_no || '—'}</td><td>{timeStr(o.closed_at || o.created_at)}</td>
                <td>{o.table_name || t('Takeaway')}{o.room_number ? ` → ${t('Room')} ${o.room_number}` : ''}</td>
                <td><Badge kind={o.status === 'paid' ? 'ok' : o.status === 'charged' ? 'info' : 'bad'}>{t(o.status === 'charged' ? 'Room' : o.status)}</Badge></td>
                <td className="right num">{money(o.total)}</td>
                <td className="right"><button className="btn sm" onClick={() => setView(o)}><Icon name="print" /></button></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan="6" className="empty">{t('No bills yet today')}</td></tr>}
          </tbody>
        </table>
      </div>
      {view && settings && <PrintModal title={view.bill_no || t('Bill')} onClose={() => setView(null)}><OrderReceipt order={view} settings={settings} /></PrintModal>}
    </>
  )
}

// ------------------------------------------------------------------ taking an order
function OrderScreen({ orderId, onBack }) {
  const { t, lang } = useT()
  const { user, settings, isVat } = useAuth()
  const run = useRun()
  const [order, setOrder] = useState(null)
  const [menu, setMenu] = useState([])
  const [cat, setCat] = useState('all')
  const [q, setQ] = useState('')
  const [pane, setPane] = useState('menu')
  const [modal, setModal] = useState(null) // pay | room | edit | print
  const isMgr = user.role === 'owner' || user.role === 'manager'

  const load = useCallback(() => api.get('/orders/' + orderId).then(setOrder), [orderId])
  useEffect(() => { load().catch(() => onBack()) ; api.get('/menu').then(setMenu).catch(() => {}) }, [load, onBack])

  const act = async (fn, ok) => { const o = await run(fn, ok); if (o && o !== true) setOrder(o) }

  const items = useMemo(() => {
    const all = menu.flatMap((c) => c.items.filter((i) => i.active).map((i) => ({ ...i, cat: c.id })))
    const s = q.trim().toLowerCase()
    return all.filter((i) => (cat === 'all' || i.cat === cat) && (!s || i.name.toLowerCase().includes(s) || (i.name_ne || '').includes(s)))
  }, [menu, cat, q])

  if (!order) return <Loading />
  const lines = order.items
  const unsent = lines.filter((i) => i.kot_no == null)
  const count = lines.reduce((a, i) => a + i.qty, 0)
  const open = order.status === 'open'
  const title = order.table_name ? `${t('Table')} ${order.table_name}` : `${t('Takeaway')} #${order.id}`

  // A table tapped by mistake (nothing ordered) is released again instead of staying "busy"
  const goBack = async () => {
    if (open && lines.length === 0) { try { await api.del('/orders/' + order.id) } catch { /* it just stays open */ } }
    onBack()
  }
  const add = (mi) => act(() => api.post(`/orders/${order.id}/items`, { menu_item_id: mi.id, qty: 1 }))
  const setQty = (it, n) => n < 1 ? cancel(it) : act(() => api.patch(`/orders/${order.id}/items/${it.id}`, { qty: n }))
  const cancel = async (it) => {
    if (it.kot_no != null && !window.confirm(t('This was already sent to the kitchen. Cancel it?'))) return
    act(() => api.del(`/orders/${order.id}/items/${it.id}`))
  }
  const sendKot = () => act(() => api.post(`/orders/${order.id}/kot`), 'Sent to kitchen')
  const voidBill = async () => {
    const reason = window.prompt(t('Why are you cancelling this bill?'))
    if (reason === null) return
    if (await run(() => api.post(`/orders/${order.id}/void`, { reason }), 'Bill cancelled')) onBack()
  }

  return (
    <>
      <div className="page-head">
        <button className="btn" onClick={goBack}>← {t('Back')}</button>
        <h1>{title}</h1>
        <span className="spacer" />
        {open && <button className="btn sm" onClick={() => setModal('edit')}>{t('More')}</button>}
      </div>

      <div className="order-tabs mb">
        <div className="chips" style={{ width: '100%' }}>
          <button className={'chip' + (pane === 'menu' ? ' active' : '')} style={{ flex: 1 }} onClick={() => setPane('menu')}>{t('Menu')}</button>
          <button className={'chip' + (pane === 'cart' ? ' active' : '')} style={{ flex: 1 }} onClick={() => setPane('cart')}>{t('Bill')} ({num(count)}) · {money(order.total, { round: true })}</button>
        </div>
      </div>

      <div className="order-screen" data-pane={pane}>
        <div className="menu-pane col">
          <Search value={q} onChange={setQ} placeholder="Search menu" />
          <div className="chips">
            <button className={'chip' + (cat === 'all' ? ' active' : '')} onClick={() => setCat('all')}>{t('All')}</button>
            {menu.map((c) => <button key={c.id} className={'chip' + (cat === c.id ? ' active' : '')} onClick={() => setCat(c.id)}>{nameOf(c, lang)}</button>)}
          </div>
          <div className="menu-grid">
            {items.map((i) => (
              <button key={i.id} className="menu-card" onClick={() => add(i)}>
                <span className="nm">{nameOf(i, lang)}</span>
                <span className="pr num">{money(i.price)}</span>
              </button>
            ))}
            {items.length === 0 && <div className="empty">{t('Nothing found')}</div>}
          </div>
        </div>

        <aside className="cart">
          <div className="cart-lines">
            {lines.length === 0 && <div className="empty">{t('Tap items to add them')}</div>}
            {lines.map((i) => (
              <div className="cart-line" key={i.id}>
                <div className="nm">
                  {lang === 'ne' && i.name_ne ? i.name_ne : i.name}
                  <div className="tiny muted num">{money(i.price)}
                    {i.kot_no != null ? <> · <Badge kind={i.status === 'ready' ? 'ok' : i.status === 'served' ? '' : 'info'}>KOT {num(i.kot_no)} · {t(i.status)}</Badge></> : <> · <Badge kind="bad">{t('Not sent')}</Badge></>}
                  </div>
                </div>
                {open && i.kot_no == null ? (
                  <div className="qty">
                    <button onClick={() => setQty(i, i.qty - 1)} aria-label="−">−</button>
                    <QtyInput value={i.qty} onCommit={(n) => setQty(i, n)} label={t('Quantity')} />
                    <button onClick={() => setQty(i, i.qty + 1)} aria-label="+">+</button>
                  </div>
                ) : <b className="num">×{num(i.qty)}</b>}
                <b className="num" style={{ minWidth: 64, textAlign: 'right' }}>{money(i.price * i.qty)}</b>
                {open && <button className="btn ghost sm icon" onClick={() => cancel(i)} aria-label={t('Remove')}><Icon name="trash" /></button>}
              </div>
            ))}
          </div>
          <div className="totals">
            <div className="ln"><span>{t('Subtotal')}</span><span className="num">{money(order.subtotal)}</span></div>
            {order.discount > 0 && <div className="ln"><span>{t('Discount')}</span><span className="num">-{money(order.discount)}</span></div>}
            {order.service_charge > 0 && <div className="ln"><span>{t('Service charge')} {num(settings?.service_rate)}%</span><span className="num">{money(order.service_charge)}</span></div>}
            {isVat && <div className="ln"><span>{t('VAT')} {num(settings?.vat_rate)}%</span><span className="num">{money(order.vat)}</span></div>}
            <div className="ln grand"><span>{t('TOTAL')}</span><span className="num">{money(order.total)}</span></div>
          </div>
          {open && (
            <div className="col" style={{ padding: 14, gap: 8 }}>
              <button className="btn lg block" disabled={!unsent.length} onClick={sendKot}><Icon name="kitchen" /> {t('Send to kitchen')} {unsent.length > 0 && `(${num(unsent.reduce((a, i) => a + i.qty, 0))})`}</button>
              <div className="grid2 keep">
                <button className="btn primary lg" disabled={!lines.length} onClick={() => setModal('pay')}>{t('Pay')}</button>
                <button className="btn lg" disabled={!lines.length} onClick={() => setModal('room')}><Icon name="rooms" /> {t('Charge to room')}</button>
              </div>
              <button className="btn sm" disabled={!lines.length} onClick={() => setModal('print')}><Icon name="print" /> {t('Print provisional bill')}</button>
            </div>
          )}
        </aside>
      </div>

      {modal === 'pay' && <PayModal order={order} onClose={() => setModal(null)} onPaid={(o) => { setOrder(o); setModal('print') }} />}
      {modal === 'room' && <RoomModal order={order} onClose={() => setModal(null)} onDone={(o) => { setOrder(o); setModal('print') }} />}
      {modal === 'edit' && <MoreModal order={order} isMgr={isMgr} onClose={() => setModal(null)} onSaved={(o) => { setOrder(o); setModal(null) }} onVoid={voidBill} />}
      {modal === 'print' && settings && (
        <PrintModal title={order.status === 'open' ? t('Provisional bill') : t('Bill')} onClose={() => { setModal(null); if (order.status !== 'open') onBack() }}>
          <OrderReceipt order={order} settings={settings} />
        </PrintModal>
      )}
    </>
  )
}

// ------------------------------------------------------------------ payment
function PayModal({ order, onClose, onPaid }) {
  const { t } = useT()
  const { settings } = useAuth()
  const run = useRun()
  const total = order.total
  const [rows, setRows] = useState([{ method: 'cash', amount: total, reference: '' }])
  const [split, setSplit] = useState(false)
  const [tender, setTender] = useState('')
  const [cust, setCust] = useState({ customer: order.customer || '', customer_pan: order.customer_pan || '' })
  const [busy, setBusy] = useState(false)

  const sum = Math.round(rows.reduce((a, r) => a + (Number(r.amount) || 0), 0) * 100) / 100
  const remaining = Math.round((total - sum) * 100) / 100
  const upd = (i, patch) => setRows(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)))
  const addRow = () => setRows([...rows, { method: 'esewa', amount: Math.max(remaining, 0), reference: '' }])
  const cashRow = rows.length === 1 && rows[0].method === 'cash'
  const change = cashRow && Number(tender) > total ? Math.round((Number(tender) - total) * 100) / 100 : 0
  const hints = { esewa: settings?.esewa_id, khalti: settings?.khalti_id, fonepay: settings?.fonepay_note }

  const pay = async () => {
    setBusy(true)
    const o = await run(() => api.post(`/orders/${order.id}/pay`, { payments: rows.map((r) => ({ ...r, amount: Number(r.amount) })), ...cust }), 'Payment received')
    setBusy(false)
    if (o && o !== true) onPaid(o)
  }
  const roundUps = [...new Set([Math.ceil(total / 100) * 100, Math.ceil(total / 500) * 500, Math.ceil(total / 1000) * 1000, 2000, 5000].filter((v) => v >= total))].slice(0, 4)

  return (
    <Modal title={`${t('Pay')} · ${money(total)}`} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>{t('Cancel')}</button>
      <button className="btn primary lg" disabled={busy || Math.abs(remaining) > 0.009} onClick={pay}>{t('Confirm payment')}</button>
    </>}>
      <div className="form">
        {rows.map((r, i) => (
          <div key={i} className="col" style={{ gap: 8 }}>
            {(split || i === 0) && (
              <div className="paymethods">
                {METHODS.map(([m]) => (
                  <button key={m} className={`pm ${m}` + (r.method === m ? ' on' : '')} onClick={() => upd(i, { method: m })}>{methodLabel(m)}</button>
                ))}
              </div>
            )}
            {split && (
              <div className="row nowrap">
                <input type="number" inputMode="decimal" value={r.amount} onChange={(e) => upd(i, { amount: e.target.value })} aria-label={t('Amount')} />
                {rows.length > 1 && <button className="btn sm icon" onClick={() => setRows(rows.filter((_, k) => k !== i))} aria-label={t('Remove')}><Icon name="x" /></button>}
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

        {cashRow && (
          <Field label="Cash received (to calculate change)">
            <input type="number" inputMode="decimal" value={tender} onChange={(e) => setTender(e.target.value)} placeholder={String(total)} />
            <div className="chips">{roundUps.map((v) => <button key={v} className="chip" onClick={() => setTender(String(v))}>{num(v)}</button>)}</div>
            {change > 0 && <div className="alert" style={{ background: 'var(--brand-soft)', color: 'var(--brand-strong)', fontSize: 18, fontWeight: 800 }}>{t('Give change')}: {money(change)}</div>}
          </Field>
        )}

        {!split ? (
          <button className="btn sm" onClick={() => { setSplit(true); }}>{t('Split between payment methods')}</button>
        ) : (
          <div className="row">
            <button className="btn sm" onClick={addRow}><Icon name="plus" /> {t('Add method')}</button>
            <span className={remaining === 0 ? 'badge ok' : 'badge bad'}>{remaining === 0 ? '✓' : `${t('Remaining')}: ${money(remaining)}`}</span>
          </div>
        )}

        <details>
          <summary className="small muted" style={{ cursor: 'pointer' }}>{t('Customer name / PAN on bill (optional)')}</summary>
          <div className="grid2 mt">
            <input placeholder={t('Customer name')} value={cust.customer} onChange={(e) => setCust({ ...cust, customer: e.target.value })} />
            <input placeholder={t('Customer PAN')} value={cust.customer_pan} onChange={(e) => setCust({ ...cust, customer_pan: e.target.value })} />
          </div>
        </details>
      </div>
    </Modal>
  )
}

function RoomModal({ order, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const { data, loading } = useLoad(() => api.get('/stays?status=in'), [])
  const [sel, setSel] = useState(null)
  const go = async () => {
    const o = await run(() => api.post(`/orders/${order.id}/charge-room`, { stay_id: sel }), 'Added to room bill')
    if (o && o !== true) onDone(o)
  }
  return (
    <Modal title={t('Charge to room')} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>{t('Cancel')}</button>
      <button className="btn primary" disabled={!sel} onClick={go}>{t('Add to room bill')} · {money(order.total)}</button>
    </>}>
      {loading && <Loading />}
      {data && data.length === 0 && <div className="empty">{t('No guests are checked in')}</div>}
      <div className="col">
        {data?.map((s) => (
          <button key={s.id} className={'card row nowrap' + (sel === s.id ? '' : '')} style={{ textAlign: 'left', font: 'inherit', borderColor: sel === s.id ? 'var(--brand)' : undefined, borderWidth: 2 }} onClick={() => setSel(s.id)}>
            <span className="badge info">{s.room_number}</span><b>{s.guest_name}</b><span className="spacer" />
            {sel === s.id && <Icon name="check" />}
          </button>
        ))}
      </div>
      <p className="small muted">{t('The guest pays this with their room bill at check-out.')}</p>
    </Modal>
  )
}

function MoreModal({ order, isMgr, onClose, onSaved, onVoid }) {
  const { t } = useT()
  const run = useRun()
  const { data: tables } = useLoad(() => api.get('/tables'), [])
  const [f, setF] = useState({ discount: order.discount || 0, note: order.note || '', table_id: order.table_id })
  const free = tables?.filter((x) => !x.order || x.id === order.table_id) || []
  const save = async () => {
    const body = { note: f.note }
    if (isMgr) body.discount = Number(f.discount) || 0
    if (f.table_id && f.table_id !== order.table_id) body.table_id = f.table_id
    const o = await run(() => api.patch('/orders/' + order.id, body), 'Saved')
    if (o && o !== true) onSaved(o)
  }
  return (
    <Modal title={t('Bill options')} onClose={onClose} footer={<>
      <button className="btn danger" onClick={onVoid}>{t('Cancel whole bill')}</button><span className="spacer" />
      <button className="btn primary" onClick={save}>{t('Save')}</button>
    </>}>
      <div className="form">
        {isMgr ? (
          <Field label="Discount (Rs, before tax)"><input type="number" inputMode="decimal" value={f.discount} onChange={(e) => setF({ ...f, discount: e.target.value })} /></Field>
        ) : <div className="alert">{t('Only the manager can give a discount')}</div>}
        {order.table_id && (
          <Field label="Move to table">
            <select value={f.table_id || ''} onChange={(e) => setF({ ...f, table_id: Number(e.target.value) })}>
              {free.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </Field>
        )}
        <Field label="Note"><input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
      </div>
    </Modal>
  )
}
