// Printable bills. Rendered inside #print-area so only the bill prints (80mm thermal roll or A4).
import { useState } from 'react'
import { adDate, bsDate, money, num, qty, timeStr } from '../format'
import { useT } from '../i18n'
import { Icon, Modal, methodLabel } from '../ui'

export function PrintModal({ title, onClose, children }) {
  const { t } = useT()
  const [size, setSize] = useState('80')
  return (
    <Modal wide title={title} onClose={onClose} footer={<>
      <div className="langtoggle" role="group" aria-label="Paper size">
        <button className={size === '80' ? 'on' : ''} onClick={() => setSize('80')}>80mm</button>
        <button className={size === 'a4' ? 'on' : ''} onClick={() => setSize('a4')}>A4</button>
      </div>
      <button className="btn" onClick={onClose}>{t('Close')}</button>
      <button className="btn primary" onClick={() => window.print()}><Icon name="print" /> {t('Print')}</button>
    </>}>
      <div className="screen-paper" style={{ overflowX: 'auto' }}>
        <div id="print-area" className={'receipt' + (size === 'a4' ? ' a4' : '')}>{children}</div>
      </div>
    </Modal>
  )
}

function Header({ s, title, billNo, at }) {
  const { t } = useT()
  return (
    <>
      <h3>{s.business_name}</h3>
      <div className="c">{s.address}{s.phone ? ' · ' + s.phone : ''}</div>
      {s.pan && <div className="c b">{t(s.tax_mode === 'vat' ? 'VAT / PAN No.' : 'PAN')}: {s.pan}</div>}
      <hr />
      <div className="c b">{title}</div>
      <div className="ln"><span>{t('Bill no.')}: {billNo || '—'}</span></div>
      {at && <><div>{t('Date')}: {bsDate(at)} ({adDate(at)})</div><div>{t('Time')}: {timeStr(at)}</div></>}
    </>
  )
}

function Totals({ rows }) {
  return rows.filter(Boolean).map(([k, v, bold], i) => (
    <div key={i} className={'ln' + (bold ? ' b' : '')} style={bold ? { fontSize: '1.15em' } : undefined}><span>{k}</span><span>{v}</span></div>
  ))
}

export function OrderReceipt({ order, settings: s }) {
  const { t } = useT()
  const vat = Number(s.vat_rate), sc = Number(s.service_rate)
  const paid = order.status === 'paid'
  const showVat = s.tax_mode === 'vat' || order.vat > 0 // old VAT bills still reprint with VAT
  return (
    <>
      <Header s={s} billNo={order.bill_no} at={order.closed_at || order.created_at}
        title={order.status === 'open' ? t(s.tax_mode === 'vat' ? 'PROVISIONAL BILL (not a tax invoice)' : 'PROVISIONAL BILL') : t(order.vat > 0 ? 'TAX INVOICE' : 'INVOICE')} />
      <div className="ln"><span>{order.table_name ? `${t('Table')}: ${order.table_name}` : t('Takeaway')}</span>
        {order.room_number && <span>{t('Room')} {order.room_number}</span>}</div>
      {order.customer && <div>{t('Customer')}: {order.customer}</div>}
      {order.customer_pan && <div>{t('Customer PAN')}: {order.customer_pan}</div>}
      <hr />
      <div className="it b"><span>{t('Item')}</span><span>{t('Qty')}</span><span>{t('Amount')}</span></div>
      {order.items.map((i) => (
        <div className="it" key={i.id}><span>{i.name}</span><span>{qty(i.qty)} × {num(i.price)}</span><span>{num(i.price * i.qty, 2)}</span></div>
      ))}
      <hr />
      <Totals rows={[
        [t('Subtotal'), num(order.subtotal, 2)],
        order.discount > 0 && [t('Discount'), '-' + num(order.discount, 2)],
        order.service_charge > 0 && [`${t('Service charge')} ${num(sc)}%`, num(order.service_charge, 2)],
        showVat && [`${t('VAT')} ${num(vat)}%`, num(order.vat, 2)],
        [t('TOTAL'), money(order.total), true],
      ]} />
      <hr />
      {paid && order.payments.map((p) => (
        <div className="ln" key={p.id}><span>{methodLabel(p.method)}{p.reference ? ` (${p.reference})` : ''}</span><span>{num(p.amount, 2)}</span></div>
      ))}
      {order.status === 'charged' && <div className="c b">{t('Charged to Room')} {order.room_number} — {order.guest_name}</div>}
      <hr />
      <div className="c">{s.bill_footer}</div>
    </>
  )
}

export function StayInvoice({ stay, settings: s }) {
  const { t } = useT()
  const b = stay.bill
  const showVat = s.tax_mode === 'vat' || b.vat > 0
  const vat = Number(s.vat_rate), sc = Number(s.service_rate)
  return (
    <>
      <Header s={s} billNo={stay.bill_no} at={stay.checkout_at || new Date()}
        title={stay.status === 'out' ? t(b.vat > 0 ? 'TAX INVOICE – ROOM' : 'INVOICE – ROOM') : t(s.tax_mode === 'vat' ? 'PROVISIONAL BILL (not a tax invoice)' : 'PROVISIONAL BILL')} />
      <hr />
      <div>{t('Guest')}: <b>{stay.guest_name}</b></div>
      {stay.customer_pan && <div>{t('Customer PAN')}: {stay.customer_pan}</div>}
      <div>{t('Room')}: {stay.room_number} ({stay.room_type})</div>
      <div>{t('Check-in')}: {bsDate(stay.checkin_at)} ({adDate(stay.checkin_at)})</div>
      <div>{t('Check-out')}: {stay.checkout_at ? `${bsDate(stay.checkout_at)} (${adDate(stay.checkout_at)})` : '—'}</div>
      <hr />
      <div className="ln"><span>{t('Room charge')}</span><span>{num(b.room_charge, 2)}</span></div>
      <div>&nbsp;&nbsp;{num(b.nights)} {t('night(s)')} × {num(stay.rate)}</div>
      {stay.folio.map((f) => <div className="ln" key={f.id}><span>{f.description} {f.qty !== 1 ? `× ${qty(f.qty)}` : ''}</span><span>{num(f.qty * f.price, 2)}</span></div>)}
      <hr />
      <Totals rows={[
        b.discount > 0 && [t('Discount'), '-' + num(b.discount, 2)],
        [t('Room subtotal'), num(b.subtotal, 2)],
        b.service_charge > 0 && [`${t('Service charge')} ${num(sc)}%`, num(b.service_charge, 2)],
        showVat && [`${t('VAT')} ${num(vat)}%`, num(b.vat, 2)],
        [t('Room total'), num(b.room_total, 2), true],
      ]} />
      {b.restaurant_orders.length > 0 && <>
        <hr />
        <div className="b">{t('Restaurant bills')}</div>
        {b.restaurant_orders.map((o) => <div className="ln" key={o.id}><span>{o.bill_no}</span><span>{num(o.total, 2)}</span></div>)}
        <div className="ln b"><span>{t('Restaurant total')}</span><span>{num(b.restaurant_total, 2)}</span></div>
      </>}
      <hr />
      <Totals rows={[
        [t('GRAND TOTAL'), money(b.grand_total), true],
        ...b.payments.map((p) => [`${p.kind === 'advance' ? t('Advance') : t('Paid')} – ${methodLabel(p.method)}`, '-' + num(p.amount, 2)]),
        [t('Balance due'), money(b.due), true],
      ]} />
      <hr />
      <div className="c">{s.bill_footer}</div>
    </>
  )
}
