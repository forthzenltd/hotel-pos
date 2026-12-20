import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import PaymentPicker from '../components/PaymentPicker'
import { PrintModal, StayInvoice } from '../components/Receipt'
import { adDate, bsDate, dateBoth, money, num, qty, timeStr } from '../format'
import { useT } from '../i18n'
import { Badge, ErrorBox, Field, In, Icon, Loading, METHODS, Modal, Search, Tabs, methodLabel, roomType, useLoad, useRun } from '../ui'

const STATUS = { available: 'ok', occupied: 'bad', cleaning: 'warn', maintenance: '' }
const ID_TYPES = ['Citizenship', 'Passport', 'Driving licence', 'Voter ID', 'National ID', 'Other']
const NATIONS = ['Nepali', 'Indian', 'Chinese', 'American', 'British', 'Australian', 'German', 'French', 'Japanese', 'Korean', 'Other']

export default function Rooms() {
  const { t, lang } = useT()
  const [tab, setTab] = useState('rooms')
  const [hist, setHist] = useState('out')  // guest history: out | cancelled
  const { data: rooms, error, loading, reload } = useLoad(() => api.get('/rooms'), [], 20000)
  const [filter, setFilter] = useState('all')
  const [pick, setPick] = useState(null) // room for check-in / status
  const [stayId, setStayId] = useState(null)

  const counts = rooms ? rooms.reduce((a, r) => ({ ...a, [r.status]: (a[r.status] || 0) + 1 }), {}) : {}
  const floors = rooms ? [...new Set(rooms.map((r) => r.floor))].sort() : []

  return (
    <>
      <div className="page-head"><h1>{t('Rooms')}</h1></div>
      <Tabs value={tab} onChange={setTab} tabs={[['rooms', 'Room board'], ['inhouse', 'In-house guests'], ['history', 'Guest history']]}
        help={{
          rooms: 'All rooms at a glance. Tap a free room to check a guest in, or an occupied room to see the bill, take payment or check out. Cleaning = the guest has left and the room needs cleaning; tap it when it is ready.',
          inhouse: 'Guests staying in the hotel right now (not checked out yet). Tap a guest to add charges, take payment or check out. "Due" is what they still owe.',
          history: 'Guests who have already left, with their final bills. Check-ins that were cancelled by mistake are under Cancelled.',
        }} />

      {tab === 'rooms' && (
        <>
          {loading && !rooms && <Loading />}
          {error && !rooms && <ErrorBox error={error} retry={reload} />}
          {rooms && (
            <>
              <div className="chips mb">
                <button className={'chip' + (filter === 'all' ? ' active' : '')} onClick={() => setFilter('all')}>{t('All')} ({num(rooms.length)})</button>
                {Object.keys(STATUS).map((s) => (
                  <button key={s} className={'chip cap' + (filter === s ? ' active' : '')} onClick={() => setFilter(s)}>
                    <span className={'dot ' + s} /> {t(s)} ({num(counts[s] || 0)})
                  </button>
                ))}
              </div>
              {floors.map((fl) => (
                <section key={fl} className="mb">
                  <h3 className="muted mb">{t('Floor')} {num(fl)}</h3>
                  <div className="room-grid">
                    {rooms.filter((r) => r.floor === fl && (filter === 'all' || r.status === filter)).map((r) => (
                      <button key={r.id} className={'room-card ' + r.status} onClick={() => (r.stay ? setStayId(r.stay.id) : setPick(r))}>
                        <div className="row nowrap" style={{ justifyContent: 'space-between' }}>
                          <span className="no">{r.number}</span>
                          <Badge kind={STATUS[r.status]}>{t(r.status)}</Badge>
                        </div>
                        <div className="small muted">{roomType(r, lang, t)} · {money(r.rate, { round: true })}</div>
                        {r.stay && (
                          <div style={{ marginTop: 'auto' }}>
                            <div className="bold" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.stay.guest_name}</div>
                            <div className="tiny muted">{t('Leaves')} {bsDate(r.stay.expected_checkout, { year: false })}{r.stay.due > 0 && <> · <span className="nobr">{t('Due')} {money(r.stay.due, { round: true })}</span></>}</div>
                          </div>
                        )}
                      </button>
                    ))}
                  </div>
                </section>
              ))}
            </>
          )}
        </>
      )}
      {tab === 'inhouse' && <StayList params="status=in" onOpen={setStayId} />}
      {tab === 'history' && (
        <>
          <div className="chips mb" role="tablist">
            {[['out', 'Checked out'], ['cancelled', 'Cancelled']].map(([k, l]) => (
              <button key={k} role="tab" aria-selected={hist === k} className={'chip' + (hist === k ? ' active' : '')} onClick={() => setHist(k)}>{t(l)}</button>
            ))}
          </div>
          {hist === 'cancelled' && <div className="small muted mb">{t('Check-ins that were cancelled because they were a mistake. No bill was made for these.')}</div>}
          <StayList key={hist} params={'status=' + hist} search onOpen={setStayId} />
        </>
      )}

      {pick && <RoomActions room={pick} onClose={() => setPick(null)} onDone={(sid) => { setPick(null); reload(true); if (sid) setStayId(sid) }} />}
      {stayId && <StayModal id={stayId} onClose={() => { setStayId(null); reload(true) }} />}
    </>
  )
}

function StayList({ params, search, onOpen }) {
  const { t } = useT()
  const cancelled = params.includes('status=cancelled')
  const [q, setQ] = useState('')
  const { data, error, loading, reload } = useLoad(() => api.get(`/stays?${params}${q ? '&q=' + encodeURIComponent(q) : ''}`), [q])
  return (
    <div className="col">
      {search && <Search value={q} onChange={setQ} placeholder="Search name, phone, ID or bill no." />}
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox error={error} retry={reload} />}
      {data && (
        cancelled ? (
          <div className="card flush table-wrap">
            <table className="table">
              <thead><tr><th>{t('Room')}</th><th>{t('Guest')}</th><th>{t('Reason')}</th><th>{t('Cancelled on')}</th></tr></thead>
              <tbody>
                {data.map((s) => (
                  <tr key={s.id} className="click" onClick={() => onOpen(s.id)}>
                    <td><Badge kind="info">{s.room_number}</Badge></td>
                    <td><div className="bold">{s.guest_name}</div><div className="tiny muted">{s.phone || s.nationality}</div></td>
                    <td>{s.cancel_reason || <span className="muted">{t('No reason given')}</span>}<div className="tiny muted">{t('by')} {s.cancelled_by || '—'}</div></td>
                    <td className="nowrap">{adDate(s.checkout_at)} <span className="tiny muted">{timeStr(s.checkout_at)}</span></td>
                  </tr>
                ))}
                {data.length === 0 && <tr><td colSpan="4" className="empty">{t('No cancelled check-ins')}</td></tr>}
              </tbody>
            </table>
          </div>
        ) : (
        <div className="card flush table-wrap">
          <table className="table">
            <thead><tr><th>{t('Room')}</th><th>{t('Guest')}</th><th className="hide-sm">{t('Check-in')}</th><th>{t('Check-out')}</th><th className="right">{t(params.includes('in') && params.includes('status=in') ? 'Due' : 'Total')}</th></tr></thead>
            <tbody>
              {data.map((s) => (
                <tr key={s.id} className="click" onClick={() => onOpen(s.id)}>
                  <td><Badge kind="info">{s.room_number}</Badge></td>
                  <td><div className="bold">{s.guest_name}</div><div className="tiny muted">{s.phone || s.nationality}{s.bill_no ? ` · ${s.bill_no}` : ''}</div></td>
                  <td className="hide-sm">{adDate(s.checkin_at)}</td>
                  <td>{s.status === 'out' ? adDate(s.checkout_at) : bsDate(s.expected_checkout, { year: false })}</td>
                  <td className="right num">{money(s.status === 'in' ? s.due : s.grand_total, { round: true })}</td>
                </tr>
              ))}
              {data.length === 0 && <tr><td colSpan="5" className="empty">{t('Nothing found')}</td></tr>}
            </tbody>
          </table>
        </div>
        )
      )}
    </div>
  )
}

// ------------------------------------------------------------------ available / cleaning / maintenance room
function RoomActions({ room, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [mode, setMode] = useState(room.status === 'available' ? 'checkin' : 'menu')
  const setStatus = async (status) => { if (await run(() => api.post(`/rooms/${room.id}/status`, { status }), 'Updated')) onDone() }

  if (mode === 'checkin') return <CheckIn room={room} onClose={onClose} onDone={onDone} />
  return (
    <Modal title={`${t('Room')} ${room.number} · ${t(room.status)}`} onClose={onClose}>
      <div className="col">
        {room.status === 'cleaning' && <button className="btn primary lg" onClick={() => setStatus('available')}><Icon name="check" /> {t('Room is clean – mark available')}</button>}
        {room.status === 'maintenance' && <button className="btn primary lg" onClick={() => setStatus('available')}>{t('Repair finished – mark available')}</button>}
        {room.status !== 'maintenance' && <button className="btn lg" onClick={() => setStatus('maintenance')}>{t('Mark under maintenance')}</button>}
        {room.status === 'cleaning' && <button className="btn lg" onClick={() => setMode('checkin')}>{t('Check in a guest anyway')}</button>}
      </div>
    </Modal>
  )
}

function CheckIn({ room, onClose, onDone }) {
  const { t, lang } = useT()
  const run = useRun()
  const [f, setF] = useState({
    guest_name: '', phone: '', address: '', nationality: 'Nepali', id_type: 'Citizenship', id_number: '', customer_pan: '',
    adults: 1, children: 0, nights: 1, rate: room.rate, notes: '', adv_method: 'cash', adv_amount: '', adv_ref: '',
  })
  const [busy, setBusy] = useState(false)
  const [idOther, setIdOther] = useState('')  // typed when ID type = Other
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    const { adv_method, adv_amount, adv_ref, ...rest } = f
    const body = { ...rest, id_type: f.id_type === 'Other' ? idOther.trim() : f.id_type, room_id: room.id, adults: Number(f.adults) || 1, children: Number(f.children) || 0, nights: Number(f.nights) || 1, rate: Number(f.rate) }
    if (Number(adv_amount) > 0) body.advance = { method: adv_method, amount: Number(adv_amount), reference: adv_ref }
    const st = await run(() => api.post('/stays', body), 'Guest checked in')
    setBusy(false)
    if (st) onDone(st.id)
  }
  const foreign = f.nationality !== 'Nepali'
  return (
    <Modal title={`${t('Check in')} · ${t('Room')} ${room.number} (${roomType(room, lang, t)})`} onClose={onClose}
      footer={<><button type="button" className="btn" onClick={onClose}>{t('Cancel')}</button><button type="submit" form="checkin-form" className="btn primary" disabled={busy || !f.guest_name.trim() || (f.id_type === 'Other' && !idOther.trim())}>{t('Check in')}</button></>}>
      <form id="checkin-form" className="form" onSubmit={submit}>
        <Field label="Guest name" required><In form={f} set={setF} k="guest_name" required autoFocus /></Field>
        <div className="grid2">
          <Field label="Phone"><In form={f} set={setF} k="phone" type="tel" inputMode="tel" /></Field>
          <Field label="Nationality">
            <input list="nations" value={f.nationality} onChange={(e) => setF({ ...f, nationality: e.target.value, id_type: e.target.value === 'Nepali' ? 'Citizenship' : 'Passport' })} />
            <datalist id="nations">{NATIONS.map((n) => <option key={n} value={n} />)}</datalist>
          </Field>
        </div>
        <div className="grid2">
          <Field label={foreign ? 'ID type (passport required for foreigners)' : 'ID type'}>
            <select value={f.id_type} onChange={(e) => setF({ ...f, id_type: e.target.value })}>{ID_TYPES.map((x) => <option key={x} value={x}>{t(x)}</option>)}</select>
          </Field>
          <Field label="ID number"><In form={f} set={setF} k="id_number" /></Field>
        </div>
        {f.id_type === 'Other' && <Field label="Specify ID type" required><input value={idOther} onChange={(e) => setIdOther(e.target.value)} maxLength={30} placeholder={t('e.g. Student card, Work permit')} autoFocus /></Field>}
        <Field label="Address"><In form={f} set={setF} k="address" /></Field>
        <div className="grid3 keep">
          <Field label="Adults"><In form={f} set={setF} k="adults" type="number" min="1" /></Field>
          <Field label="Children"><In form={f} set={setF} k="children" type="number" min="0" /></Field>
          <Field label="Nights"><In form={f} set={setF} k="nights" type="number" min="1" /></Field>
        </div>
        <div className="grid2">
          <Field label="Rate per night (before tax)"><In form={f} set={setF} k="rate" type="number" min="0" /></Field>
          <Field label="Company PAN (for company bill)"><In form={f} set={setF} k="customer_pan" /></Field>
        </div>
        <div className="card" style={{ background: 'var(--surface-2)' }}>
          <div className="label mb">{t('Advance payment (optional)')}</div>
          <div className="grid3" style={{ gridTemplateColumns: '1fr 1fr 1fr' }}>
            <select value={f.adv_method} onChange={(e) => setF({ ...f, adv_method: e.target.value })} aria-label={t('Method')}>{METHODS.map(([m]) => <option key={m} value={m}>{methodLabel(m)}</option>)}</select>
            <In form={f} set={setF} k="adv_amount" type="number" min="0" placeholder={t('Amount')} />
            <In form={f} set={setF} k="adv_ref" placeholder={t('Txn ID')} />
          </div>
        </div>
        <Field label="Notes"><In form={f} set={setF} k="notes" /></Field>
      </form>
    </Modal>
  )
}

// ------------------------------------------------------------------ in-house guest / past stay
function StayModal({ id, onClose }) {
  const { t } = useT()
  const { user, settings, isVat } = useAuth()
  const run = useRun()
  const { data: st, error, reload } = useLoad(() => api.get('/stays/' + id), [id])
  const [sub, setSub] = useState(null) // charge | pay | checkout | move | print | edit
  const isMgr = user.role === 'owner' || user.role === 'manager'

  const act = async (fn, ok) => { const r = await run(fn, ok); if (r) reload(true); return r }
  if (!st) return <Modal title={t('Guest')} onClose={onClose}>{error ? <ErrorBox error={error} /> : <Loading />}</Modal>
  const b = st.bill
  const inn = st.status === 'in'
  const cancelled = st.status === 'cancelled'

  return (
    <>
      <Modal wide title={`${t('Room')} ${st.room_number} · ${st.guest_name}`} onClose={onClose}
        footer={inn ? <>
          {isMgr && <button className="btn danger-ghost" style={{ marginRight: 'auto' }} onClick={() => setSub('cancel')}>{t('Cancel check-in')}</button>}
          <button className="btn" onClick={() => setSub('print')}><Icon name="print" /> {t('Print bill')}</button>
          <button className="btn" onClick={() => setSub('move')}>{t('Change room')}</button>
          <button className="btn" onClick={() => setSub('pay')}>{t('Take payment')}</button>
          <button className="btn primary" onClick={() => setSub('checkout')}>{t('Check out')}</button>
        </> : cancelled ? null : <button className="btn primary" onClick={() => setSub('print')}><Icon name="print" /> {t('Print invoice')}</button>}>
        {cancelled && <div className="alert bad mb">{t('This check-in was cancelled on {date} by {by}.', { date: `${dateBoth(st.checkout_at)} ${timeStr(st.checkout_at)}`, by: st.cancelled_by || '—' })} {st.cancel_reason ? `${t('Reason')}: ${st.cancel_reason}` : t('No reason given')}</div>}
        <div className="grid2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))', alignItems: 'start' }}>
          <div className="col">
            <dl className="kv">
              <dt>{t('Guest')}</dt><dd>{st.guest_name}</dd>
              {st.phone && <><dt>{t('Phone')}</dt><dd><a href={'tel:' + st.phone}>{st.phone}</a></dd></>}
              <dt>{t('Nationality')}</dt><dd>{st.nationality}</dd>
              {st.id_number && <><dt>{t(st.id_type || 'ID')}</dt><dd>{st.id_number}</dd></>}
              <dt>{t('Guests')}</dt><dd>{t('Adults')} {num(st.adults)}{st.children ? ` · ${t('Children')} ${num(st.children)}` : ''}</dd>
              <dt>{t('Check-in')}</dt><dd>{dateBoth(st.checkin_at)} {timeStr(st.checkin_at)}</dd>
              <dt>{inn ? t('Booked until') : cancelled ? t('Cancelled on') : t('Check-out')}</dt><dd>{dateBoth(inn ? st.expected_checkout : st.checkout_at)}</dd>
              {st.bill_no && <><dt>{t('Bill no.')}</dt><dd>{st.bill_no}</dd></>}
            </dl>
            {inn && (
              <div className="row">
                <button className="btn sm" onClick={() => act(() => api.patch('/stays/' + id, { extend_nights: -1 }))}>− {t('1 night')}</button>
                <button className="btn sm" onClick={() => act(() => api.patch('/stays/' + id, { extend_nights: 1 }))}>+ {t('1 night')}</button>
                <button className="btn sm" onClick={() => setSub('edit')}><Icon name="edit" /> {t('Edit')}</button>
              </div>
            )}
          </div>

          {!cancelled && <div className="bill-lines card">
            <div className="ln"><span>{t('Room')} {num(b.nights)} {t('night(s)')} × {money(st.rate)}</span><span className="num">{money(b.room_charge)}</span></div>
            {st.folio.map((f) => (
              <div className="ln" key={f.id}>
                <span>{f.description}{f.qty !== 1 ? ` × ${qty(f.qty)}` : ''} {inn && <button className="btn ghost sm icon" onClick={() => act(() => api.del(`/stays/${id}/folio/${f.id}`))} aria-label={t('Remove')}><Icon name="x" /></button>}</span>
                <span className="num">{money(f.qty * f.price)}</span>
              </div>
            ))}
            {b.discount > 0 && <div className="ln"><span>{t('Discount')}</span><span className="num">-{money(b.discount)}</span></div>}
            <div className="ln muted"><span>{t('Service charge')} {num(settings?.service_rate)}%</span><span className="num">{money(b.service_charge)}</span></div>
            {isVat && <div className="ln muted"><span>{t('VAT')} {num(settings?.vat_rate)}%</span><span className="num">{money(b.vat)}</span></div>}
            <div className="ln bold"><span>{t('Room total')}</span><span className="num">{money(b.room_total)}</span></div>
            {b.restaurant_orders.map((o) => (
              <div className="ln" key={o.id}><span>{t('Restaurant')} <span className="tiny muted">{o.bill_no}</span></span><span className="num">{money(o.total)}</span></div>
            ))}
            <div className="ln total"><span>{t('GRAND TOTAL')}</span><span className="num">{money(b.grand_total)}</span></div>
            {b.payments.map((p) => (
              <div className="ln muted" key={p.id}><span>{p.kind === 'advance' ? t('Advance') : t('Paid')} · {methodLabel(p.method)} · {adDate(p.created_at)}</span><span className="num">-{money(p.amount)}</span></div>
            ))}
            <div className={'ln ' + (b.due > 0 ? 'due' : 'bold')}><span>{t('Balance due')}</span><span className="num">{money(b.due)}</span></div>
            {inn && <button className="btn sm mt" onClick={() => setSub('charge')}><Icon name="plus" /> {t('Add charge')}</button>}
          </div>}
        </div>
      </Modal>

      {sub === 'charge' && <ChargeModal id={id} onClose={() => setSub(null)} onDone={() => { setSub(null); reload(true) }} />}
      {sub === 'cancel' && <CancelStayModal st={st} onClose={() => setSub(null)} onDone={onClose} />}
      {sub === 'pay' && <AdvanceModal id={id} due={b.due} onClose={() => setSub(null)} onDone={() => { setSub(null); reload(true) }} />}
      {sub === 'move' && <MoveModal id={id} onClose={() => setSub(null)} onDone={() => { setSub(null); reload(true) }} />}
      {sub === 'edit' && <EditStay st={st} isMgr={isMgr} onClose={() => setSub(null)} onDone={() => { setSub(null); reload(true) }} />}
      {sub === 'checkout' && <CheckoutModal st={st} onClose={() => setSub(null)} onDone={() => { reload(true); setSub('print') }} />}
      {sub === 'print' && settings && <PrintModal title={t('Guest bill')} onClose={() => setSub(null)}><StayInvoice stay={st} settings={settings} /></PrintModal>}
    </>
  )
}

/** "Are you sure?" for undoing a check-in made by mistake. The server refuses if money was already taken. */
function CancelStayModal({ st, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [reason, setReason] = useState('')
  const go = async () => { if (await run(() => api.post(`/stays/${st.id}/cancel`, { reason }), 'Check-in cancelled')) onDone() }
  return (
    <Modal title={t('Cancel this check-in?')} onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>{t('No, keep the guest')}</button><button className="btn danger" onClick={go}>{t('Yes, cancel check-in')}</button></>}>
      <div className="form">
        <div className="alert bad">{t('Are you sure you want to cancel the check-in of {guest} in Room {room}? The room becomes available again and no bill is made. Use this only if the check-in was a mistake.', { guest: st.guest_name, room: st.room_number })}</div>
        <Field label="Reason (optional)"><input value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('e.g. wrong room, guest did not arrive')} autoFocus /></Field>
        <div className="small muted">{t('If the guest already paid, or restaurant bills were charged to the room, use Check out instead.')}</div>
      </div>
    </Modal>
  )
}

function ChargeModal({ id, onClose, onDone }) {
  const { t, lang } = useT()
  const run = useRun()
  const presets = useLoad(() => api.get('/room-charges'), [])  // managed in Settings → Rooms & tables → Room bill charges
  const [f, setF] = useState({ description: '', qty: 1, price: '' })
  const save = async () => { if (await run(() => api.post(`/stays/${id}/folio`, { ...f, qty: Number(f.qty), price: Number(f.price) }), 'Charge added')) onDone() }
  return (
    <Modal title={t('Add charge to room bill')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!f.description || !f.price} onClick={save}>{t('Add')}</button></>}>
      <div className="form">
        {(presets.data || []).length > 0 && <div className="chips wrap">{presets.data.map((c) => <button key={c.id} type="button" className={'chip' + (f.description === c.name ? ' active' : '')} onClick={() => setF({ ...f, description: c.name, price: c.price || '' })}>{lang === 'ne' && c.name_ne ? c.name_ne : c.name}{c.price > 0 && <span className="muted num"> · {money(c.price, { round: true })}</span>}</button>)}</div>}
        {presets.data && presets.data.length === 0 && <div className="small muted">{t('No quick charges yet. Type a description below, or ask the owner to add some in Settings.')}</div>}
        <Field label="Description" required><In form={f} set={setF} k="description" /></Field>
        <div className="grid2"><Field label="Quantity" required><In form={f} set={setF} k="qty" type="number" min="0" /></Field><Field label="Price each (before tax)" required><In form={f} set={setF} k="price" type="number" min="0" /></Field></div>
      </div>
    </Modal>
  )
}

function AdvanceModal({ id, due, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [f, setF] = useState({ method: 'cash', amount: due > 0 ? due : '', reference: '' })
  const save = async () => { if (await run(() => api.post(`/stays/${id}/payments`, { ...f, amount: Number(f.amount) }), 'Payment saved')) onDone() }
  return (
    <Modal title={t('Take payment / advance')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!(Number(f.amount) > 0)} onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <div className="paymethods">{METHODS.map(([m]) => <button key={m} className={`pm ${m}` + (f.method === m ? ' on' : '')} onClick={() => setF({ ...f, method: m })}>{methodLabel(m)}</button>)}</div>
        <Field label="Amount" required><In form={f} set={setF} k="amount" type="number" min="0" /></Field>
        {f.method !== 'cash' && <Field label="Transaction ID / last 4 digits (optional)"><In form={f} set={setF} k="reference" /></Field>}
      </div>
    </Modal>
  )
}

function MoveModal({ id, onClose, onDone }) {
  const { t, lang } = useT()
  const run = useRun()
  const { data } = useLoad(() => api.get('/rooms'), [])
  const free = data?.filter((r) => r.status === 'available') || []
  const go = async (rid) => { if (await run(() => api.post(`/stays/${id}/move`, { room_id: rid }), 'Room changed')) onDone() }
  return (
    <Modal title={t('Change room')} onClose={onClose}>
      {!data ? <Loading /> : free.length === 0 ? <div className="empty">{t('No free rooms')}</div> : (
        <div className="room-grid">{free.map((r) => <button key={r.id} className="room-card available" onClick={() => go(r.id)}><span className="no">{r.number}</span><span className="small muted">{roomType(r, lang, t)} · {money(r.rate, { round: true })}</span></button>)}</div>
      )}
    </Modal>
  )
}

function EditStay({ st, isMgr, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [f, setF] = useState({ guest_name: st.guest_name, phone: st.phone, nationality: st.nationality, id_type: st.id_type, id_number: st.id_number, customer_pan: st.customer_pan, rate: st.rate, discount: st.discount, notes: st.notes })
  const save = async () => {
    const body = { ...f, rate: Number(f.rate) }
    if (isMgr) body.discount = Number(f.discount) || 0; else delete body.discount
    if (await run(() => api.patch('/stays/' + st.id, body), 'Saved')) onDone()
  }
  return (
    <Modal title={t('Edit guest')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <Field label="Guest name"><In form={f} set={setF} k="guest_name" /></Field>
        <div className="grid2"><Field label="Phone"><In form={f} set={setF} k="phone" /></Field><Field label="Nationality"><In form={f} set={setF} k="nationality" /></Field></div>
        <div className="grid2"><Field label="ID type"><In form={f} set={setF} k="id_type" /></Field><Field label="ID number"><In form={f} set={setF} k="id_number" /></Field></div>
        <div className="grid2"><Field label="Rate per night (before tax)"><In form={f} set={setF} k="rate" type="number" /></Field><Field label="Company PAN"><In form={f} set={setF} k="customer_pan" /></Field></div>
        {isMgr ? <Field label="Discount (Rs, before tax)"><In form={f} set={setF} k="discount" type="number" /></Field> : <div className="alert">{t('Only the manager can give a discount')}</div>}
        <Field label="Notes"><In form={f} set={setF} k="notes" /></Field>
      </div>
    </Modal>
  )
}

function CheckoutModal({ st, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  // Preview exactly what check-out will charge (nights actually stayed, not the booked nights).
  const { data: pv } = useLoad(() => api.get(`/stays/${st.id}?final=true`), [st.id])
  const [rows, setRows] = useState([])
  const [valid, setValid] = useState(false)
  const b = (pv || st).bill
  const due = b.due
  const go = async () => { if (await run(() => api.post(`/stays/${st.id}/checkout`, { payments: due > 0.01 ? rows : [] }), 'Checked out')) onDone() }
  return (
    <Modal title={t('Check out')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary lg" disabled={!pv || (due > 0.01 && !valid)} onClick={go}>{t('Confirm check-out')}</button></>}>
      <div className="form">
        {!pv && <Loading />}
        <dl className="kv">
          <dt>{t('Nights stayed')}</dt><dd className="num">{num(b.nights)}</dd>
          <dt>{t('Grand total')}</dt><dd className="num">{money(b.grand_total)}</dd>
          <dt>{t('Already paid')}</dt><dd className="num">{money(b.paid)}</dd>
          <dt className="bold">{t('Balance due')}</dt><dd className="num" style={{ fontSize: 20 }}>{money(due)}</dd>
        </dl>
        {pv && (due > 0.01 ? <PaymentPicker total={due} onChange={(r, v) => { setRows(r); setValid(v) }} />
          : due < -0.01 ? <div className="alert">{t('Guest paid more than the bill – refund')} {money(-due)}</div>
          : <div className="alert" style={{ background: 'var(--brand-soft)', color: 'var(--brand-strong)' }}>✓ {t('Fully paid')}</div>)}
      </div>
    </Modal>
  )
}
