import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { money, num, todayISO } from '../format'
import { useT } from '../i18n'
import { TaxModeCards } from '../components/TaxMode'
import ChipPicker from '../components/ChipPicker'
import MasterList from '../components/MasterList'
import { Badge, ErrorBox, Field, Icon, In, Loading, Modal, Search, Tabs, nameOf, roomType, useLoad, useRun } from '../ui'

const ROLES = [['owner', 'Owner – everything'], ['manager', 'Manager – everything except staff accounts'], ['reception', 'Reception – rooms & restaurant'], ['waiter', 'Waiter – restaurant & kitchen screen'], ['kitchen', 'Kitchen – kitchen screen only'], ['store', 'Store keeper – stock only']]

export default function Settings() {
  const { t } = useT()
  const { user } = useAuth()
  const [tab, setTab] = useState('business')
  const tabs = [['business', 'Business & tax'], ['menu', 'Menu'], ['rooms', 'Rooms & tables']]
  if (user.role === 'owner') tabs.push(['staff', 'Staff'])
  tabs.push(['backup', 'Backup'])
  return (
    <>
      <div className="page-head"><h1>{t('Settings')}</h1></div>
      <Tabs value={tab} onChange={setTab} tabs={tabs} help={{
        business: 'Your business details, registration type (VAT or PAN), service charge and what is printed on every bill.',
        menu: 'The food and drinks shown on the Restaurant screen: categories, prices, where each is prepared, and the stock each portion uses.',
        rooms: 'Your rooms and room types, the quick charges for room bills (laundry, extra bed...), and the restaurant tables.',
        staff: 'Who can log in, and what each person can see and do. Only the owner sees this.',
        backup: 'Download a copy of all your data to keep safe.',
      }} />
      {tab === 'business' && <Business />}
      {tab === 'menu' && <MenuAdmin />}
      {tab === 'rooms' && <RoomsAdmin />}
      {tab === 'staff' && <Staff />}
      {tab === 'backup' && <Backup />}
    </>
  )
}

function Business() {
  const { t } = useT()
  const { settings, reloadSettings } = useAuth()
  const run = useRun()
  const [f, setF] = useState(settings)
  if (!f) return <Loading />
  const save = async () => {
    if (f.tax_mode !== settings.tax_mode && !window.confirm(t('Change registration type? It applies to new bills only. Old bills stay as they were.'))) return
    if (await run(() => api.put('/settings', f), 'Saved')) reloadSettings()
  }
  const vat = f.tax_mode === 'vat'
  const flag = (k) => (
    <label className="check"><input type="checkbox" checked={f[k] === '1'} onChange={(e) => setF({ ...f, [k]: e.target.checked ? '1' : '0' })} /> {t(k === 'restaurant_service' ? 'Add service charge on restaurant bills' : 'Add service charge on room bills')}</label>
  )
  const dirty = JSON.stringify(f) !== JSON.stringify(settings)
  return (
    <div className="col" style={{ maxWidth: 760 }}>
      <section className="card form">
        <h2 className="sec">{t('Registration type')}</h2>
        <TaxModeCards value={f.tax_mode} onChange={(m) => setF({ ...f, tax_mode: m })} />
      </section>

      <section className="card form">
        <h2 className="sec">{t('Business details')}</h2>
        <p className="sec-sub">{t('Printed at the top of every bill.')}</p>
        <div className="grid2"><Field label="Business name"><In form={f} set={setF} k="business_name" /></Field><Field label="Business name in Nepali"><In form={f} set={setF} k="business_name_ne" /></Field></div>
        <div className="grid3"><Field label="Address"><In form={f} set={setF} k="address" /></Field><Field label="Phone"><In form={f} set={setF} k="phone" /></Field><Field label={vat ? 'VAT number (same as your PAN)' : 'PAN number'} hint="Printed on every bill"><In form={f} set={setF} k="pan" /></Field></div>
      </section>

      <section className="card form">
        <h2 className="sec">{t('Tax & service charge')}</h2>
        <div className="grid3">
          {vat && <Field label="VAT %"><In form={f} set={setF} k="vat_rate" type="number" /></Field>}
          <Field label="Service charge %"><In form={f} set={setF} k="service_rate" type="number" /></Field>
          <Field label="Fiscal year" hint="Change on Shrawan 1 – bill numbers restart"><In form={f} set={setF} k="fiscal_year" placeholder="2083/84" /></Field>
        </div>
        <div className="col" style={{ gap: 6 }}>{flag('restaurant_service')}{flag('room_service')}</div>
        <div className="alert">{vat
          ? t('Tax is calculated as: service charge on the amount, then VAT on (amount + service charge). Check with your accountant that this matches how you file.')
          : t('No VAT is added to any bill. Service charge (if switched on above) is added to the amount. Switch to "VAT registered" if you get a VAT number.')}</div>
      </section>

      <section className="card form">
        <h2 className="sec">{t('Payments & bill')}</h2>
        <p className="sec-sub">{t('Shown on bills when a customer pays with these.')}</p>
        <div className="grid3">
          <Field label="eSewa ID"><In form={f} set={setF} k="esewa_id" /></Field>
          <Field label="Khalti ID"><In form={f} set={setF} k="khalti_id" /></Field>
          <Field label="Fonepay note / merchant name"><In form={f} set={setF} k="fonepay_note" /></Field>
        </div>
        <Field label="Bill footer message"><In form={f} set={setF} k="bill_footer" /></Field>
      </section>

      <div className="savebar">
        <span className={'state' + (dirty ? ' dirty' : '')}>{dirty ? t('You have unsaved changes') : t('All changes saved')}</span>
        <button className="btn primary lg" onClick={save}>{t('Save settings')}</button>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ menu
function MenuAdmin() {
  const { t, lang } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/menu'), [])
  const [item, setItem] = useState(null)
  const [cat, setCat] = useState(null)
  const [q, setQ] = useState('')
  const [only, setOnly] = useState('all')   // category chip filter
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  const needle = q.trim().toLowerCase()
  const match = (i) => !needle || i.name.toLowerCase().includes(needle) || (i.name_ne || '').includes(q.trim())
  const shown = data.filter((c) => only === 'all' || c.id === only).map((c) => ({ ...c, shownItems: c.items.filter(match) })).filter((c) => !needle || c.shownItems.length)
  return (
    <div className="col">
      <div className="row">
        <button className="btn primary" onClick={() => setItem({ category_id: data[0]?.id, name: '', name_ne: '', price: '', station: data[0]?.station || 'kitchen', active: true, recipe: [] })}><Icon name="plus" /> {t('New menu item')}</button>
        <button className="btn" onClick={() => setCat({ name: '', name_ne: '', sort: data.length, station: 'kitchen' })}><Icon name="plus" /> {t('New category')}</button>
      </div>
      <Search value={q} onChange={setQ} placeholder="Search menu" />
      <div className="chips">
        <button className={'chip' + (only === 'all' ? ' active' : '')} onClick={() => setOnly('all')}>{t('All')} ({num(data.reduce((a, c) => a + c.items.length, 0))})</button>
        {data.map((c) => <button key={c.id} className={'chip' + (only === c.id ? ' active' : '')} onClick={() => setOnly(c.id)}>{nameOf(c, lang)} ({num(c.items.length)})</button>)}
      </div>
      {shown.length === 0 && <div className="empty">{t('Nothing found')}</div>}
      {shown.map((c) => (
        <section key={c.id} className="card flush">
          <div className="card-head" style={{ padding: '12px 16px 0' }}><h2>{nameOf(c, lang)} <Badge kind={c.station === 'bar' ? 'info' : ''}>{t(c.station === 'bar' ? 'Bar' : 'Kitchen')}</Badge></h2><button className="btn sm ghost icon" onClick={() => setCat(c)} aria-label={t('Edit')}><Icon name="edit" /></button></div>
          <div className="table-wrap"><table className="table"><tbody>
            {c.shownItems.map((i) => (
              <tr key={i.id} className="click" onClick={() => setItem({ ...i, recipe: i.recipe.map((r) => ({ inv_item_id: r.inv_item_id, qty: r.qty })) })}>
                <td><span className="bold">{i.name}</span> <span className="muted">{i.name_ne}</span></td>
                <td>{i.station !== c.station && <Badge kind="info">{t(i.station === 'bar' ? 'Bar' : 'Kitchen')}</Badge>} {!i.active && <Badge kind="bad">{t('Hidden')}</Badge>}</td>
                <td className="small muted hide-sm">{i.recipe.length ? `${i.recipe.length} ${t(i.recipe.length === 1 ? 'stock item' : 'stock items')}` : t('No stock link')}</td>
                <td className="right num bold">{money(i.price)}</td>
              </tr>
            ))}
            {c.items.length === 0 && <tr><td className="empty">{t('No items')}</td></tr>}
            {c.items.length > 0 && c.shownItems.length === 0 && <tr><td className="empty">{t('Nothing found')}</td></tr>}
          </tbody></table></div>
        </section>
      ))}
      {item && <MenuItemForm item={item} cats={data} onClose={() => setItem(null)} onDone={() => { setItem(null); reload(true) }} />}
      {cat && <CategoryForm cat={cat} onClose={() => setCat(null)} onDone={() => { setCat(null); reload(true) }} />}
    </div>
  )
}

function MenuItemForm({ item, cats, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const { data: stock } = useLoad(() => api.get('/inventory'), [])
  const [f, setF] = useState(item)
  const save = async () => {
    const body = { ...f, price: Number(f.price), category_id: Number(f.category_id), recipe: f.recipe.filter((r) => r.inv_item_id && Number(r.qty) > 0).map((r) => ({ inv_item_id: Number(r.inv_item_id), qty: Number(r.qty) })) }
    if (await run(() => (f.id ? api.put('/menu/items/' + f.id, body) : api.post('/menu/items', body)), 'Saved')) onDone()
  }
  const setR = (i, patch) => setF({ ...f, recipe: f.recipe.map((r, k) => (k === i ? { ...r, ...patch } : r)) })
  return (
    <Modal wide title={f.id ? t('Edit menu item') : t('New menu item')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!f.name.trim() || f.price === ''} onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <div className="grid2"><Field label="Name" required><In form={f} set={setF} k="name" autoFocus /></Field><Field label="Name in Nepali"><In form={f} set={setF} k="name_ne" /></Field></div>
        <div className="grid3">
          <Field label="Category" required><select value={f.category_id} onChange={(e) => setF({ ...f, category_id: e.target.value, station: cats.find((c) => c.id === Number(e.target.value))?.station || f.station })}>{cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
          <Field label="Price (before tax)" required><In form={f} set={setF} k="price" type="number" min="0" /></Field>
          <Field label="Prepared at" hint="Follows the category - change only if this item is different"><select value={f.station} onChange={(e) => setF({ ...f, station: e.target.value })}><option value="kitchen">{t('Kitchen')}</option><option value="bar">{t('Bar')}</option></select></Field>
        </div>
        <div>
          <label className="check"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} /> {t('Show on POS menu')}</label>
          <div className="tiny muted">{t('Ticked: waiters can order this item. Untick to hide it for now (for example when it is finished or out of season). Old bills are not affected, and you can tick it again any time.')}</div>
        </div>
        <div className="card" style={{ background: 'var(--surface-2)' }}>
          <div className="label">{t('Stock used per portion (reduces stock automatically when sent to kitchen)')}</div>
          <div className="tiny muted mb">{t('Optional. Fill this in only when one portion always uses the same amount (for example 1 bottle per beer). If the amount changes each time, such as chicken for momo, leave it empty and reduce the stock by hand: Stock → Update stock → Used in kitchen.')}</div>
          {f.recipe.map((r, i) => {
            const s = stock?.find((x) => x.id === Number(r.inv_item_id))
            return (
              <div key={i} className="row nowrap mb">
                <select value={r.inv_item_id} onChange={(e) => setR(i, { inv_item_id: e.target.value })}><option value="">{t('Choose stock item')}</option>{stock?.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}</select>
                <input type="number" inputMode="decimal" style={{ maxWidth: 110 }} value={r.qty} onChange={(e) => setR(i, { qty: e.target.value })} placeholder={s ? s.unit : t('Qty')} />
                <button className="btn sm icon" onClick={() => setF({ ...f, recipe: f.recipe.filter((_, k) => k !== i) })} aria-label={t('Remove')}><Icon name="x" /></button>
              </div>
            )
          })}
          <button className="btn sm" onClick={() => setF({ ...f, recipe: [...f.recipe, { inv_item_id: '', qty: '' }] })}><Icon name="plus" /> {t('Add stock item')}</button>
        </div>
      </div>
    </Modal>
  )
}

const STATIONS = [['kitchen', 'Kitchen'], ['bar', 'Bar']]

function CategoryForm({ cat, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [f, setF] = useState({ station: 'kitchen', ...cat })
  const save = async () => {
    const body = { name: f.name, name_ne: f.name_ne, sort: Number(f.sort) || 0, station: f.station }
    if (await run(() => (f.id ? api.put('/menu/categories/' + f.id, body) : api.post('/menu/categories', body)), 'Saved')) onDone()
  }
  const moving = f.id && f.station !== cat.station && (cat.items?.length || 0) > 0
  return (
    <Modal title={f.id ? t('Edit category') : t('New category')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!f.name.trim()} onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <Field label="Name" required><In form={f} set={setF} k="name" autoFocus /></Field>
        <Field label="Name in Nepali"><In form={f} set={setF} k="name_ne" /></Field>
        <Field label="Prepared at" hint="Orders for this category's items go to this screen in Kitchen">
          <div className="chips" role="radiogroup" aria-label={t('Prepared at')}>
            {STATIONS.map(([k, l]) => <button key={k} type="button" role="radio" aria-checked={f.station === k} className={'chip' + (f.station === k ? ' active' : '')} onClick={() => setF({ ...f, station: k })}>{t(l)}</button>)}
          </div>
        </Field>
        {moving && <div className="alert">{t('Items already in this category ({n}) will also be prepared at {where}.',{ n: cat.items.length, where: t(f.station === 'bar' ? 'Bar' : 'Kitchen') })}</div>}
        <Field label="Order on screen"><In form={f} set={setF} k="sort" type="number" /></Field>
      </div>
    </Modal>
  )
}

// ------------------------------------------------------------------ rooms & tables
function RoomsAdmin() {
  const { t, lang } = useT()
  const run = useRun()
  const rooms = useLoad(() => api.get('/rooms'), [])
  const types = useLoad(() => api.get('/room-types'), [])
  const charges = useLoad(() => api.get('/room-charges'), [])
  const typeList = types.data || []
  // tapping a type fills in its usual rate (only when adding a new room - never overwrite an existing room's rate)
  const pickType = (name) => {
    const ty = typeList.find((x) => x.name === name)
    setRoom((r) => ({ ...r, type: name, ...(!r.id && ty?.rate > 0 ? { rate: ty.rate } : {}) }))
  }
  const tables = useLoad(() => api.get('/tables'), [])
  const [room, setRoom] = useState(null)
  const [table, setTable] = useState(null)
  const saveRoom = async () => {
    const b = { number: room.number, type: room.type, floor: Number(room.floor) || 1, rate: Number(room.rate) || 0, notes: room.notes || '' }
    if (await run(() => (room.id ? api.put('/rooms/' + room.id, b) : api.post('/rooms', b)), 'Saved')) { setRoom(null); rooms.reload(true); types.reload(true) }
  }
  const saveTable = async () => {
    const b = { name: table.name, seats: Number(table.seats) || 4, active: true }
    if (await run(() => (table.id ? api.put('/tables/' + table.id, b) : api.post('/tables', b)), 'Saved')) { setTable(null); tables.reload(true) }
  }
  const [part, setPart] = useState('rooms')
  const roomList = rooms.data || []
  const floors = [...new Set(roomList.map((r) => r.floor))].sort((x, y) => x - y)
  const newRoom = () => { const d = typeList.find((x) => x.name === 'Double') || typeList[0]; setRoom({ number: '', type: d?.name || '', floor: 1, rate: d?.rate || '' }) }
  return (
    <div className="col">
      <div className="chips" role="tablist">
        {[['rooms', 'Rooms', roomList.length], ['types', 'Room types', typeList.length], ['charges', 'Room bill charges', (charges.data || []).length], ['tables', 'Restaurant tables', (tables.data || []).length]].map(([k, l, n]) => (
          <button key={k} role="tab" aria-selected={part === k} className={'chip' + (part === k ? ' active' : '')} onClick={() => setPart(k)}>{t(l)} ({num(n)})</button>
        ))}
      </div>

      {part === 'rooms' && (
        <section className="card">
          <div className="card-head">
            <div><h2>{t('Rooms')}</h2><div className="small muted">{t('Rates are per night before service charge and VAT.')} {t('Tap a room to change it.')}</div></div>
            <span className="spacer" /><button className="btn primary" onClick={newRoom}><Icon name="plus" /> {t('Add room')}</button>
          </div>
          {!rooms.data && <Loading />}
          {floors.map((fl) => {
            const list = roomList.filter((r) => r.floor === fl)
            return (
              <div key={fl} className="floor-block">
                <div className="floor-head"><b>{t('Floor')} {num(fl)}</b><span className="muted small">{num(list.length)} {t(list.length === 1 ? 'room' : 'rooms')}</span></div>
                <div className="tile-grid">
                  {list.map((r) => (
                    <button key={r.id} className="tile" onClick={() => setRoom(r)} aria-label={`${t('Room')} ${r.number}, ${t('Edit')}`}>
                      <span className="no">{r.number}</span>
                      <span className="small muted">{roomType(r, lang, t)}</span>
                      <span className="num bold small">{money(r.rate, { round: true })}</span>
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </section>
      )}

      {part === 'types' && <div className="alert info small">{t('Room types (Single, Double, Deluxe...) are used when you add a room. The usual rate fills in the rate for a new room, which you can still change.')}</div>}
      {part === 'types' && (types.data
        ? <MasterList title="Room types" noun="room type" addLabel="Add room type" endpoint="/room-types" items={typeList} onChange={() => { types.reload(true); rooms.reload(true) }}
            used={['room', 'rooms']} renameHint="Renaming also updates the {n} rooms that use it." withRate />
        : types.error ? <ErrorBox error={types.error} retry={types.reload} /> : <Loading />)}

      {part === 'charges' && (
        <>
          <div className="alert info small">{t('These quick buttons appear when staff add a charge to a room bill (Rooms → guest → Add charge). They are the same for every room.')}</div>
          {charges.data
            ? <MasterList title="Room bill charges" noun="charge" addLabel="Add charge" endpoint="/room-charges" items={charges.data} onChange={() => charges.reload(true)} withPrice />
            : charges.error ? <ErrorBox error={charges.error === 'Not Found' ? t('The server needs to be restarted to use this. Close the black start.bat window and run start.bat again.') : charges.error} retry={charges.reload} /> : <Loading />}
        </>
      )}

      {part === 'tables' && (
        <section className="card">
          <div className="card-head">
            <div><h2>{t('Restaurant tables')}</h2><div className="small muted">{t('These appear on the Restaurant screen. Tap a table to change it.')}</div></div>
            <span className="spacer" /><button className="btn primary" onClick={() => setTable({ name: '', seats: 4 })}><Icon name="plus" /> {t('Add table')}</button>
          </div>
          {!tables.data && <Loading />}
          <div className="tile-grid">
            {tables.data?.map((x) => (
              <button key={x.id} className="tile" onClick={() => setTable(x)} aria-label={`${x.name}, ${t('Edit')}`}>
                <span className="no">{x.name}</span>
                <span className="small muted">{num(x.seats)} {t('seats')}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {room && (
        <Modal title={room.id ? `${t('Room')} ${room.number}` : t('Add room')} onClose={() => setRoom(null)} footer={<><button className="btn" onClick={() => setRoom(null)}>{t('Cancel')}</button><button className="btn primary" disabled={!room.number.trim() || !room.type} onClick={saveRoom}>{t('Save')}</button></>}>
          <div className="form">
            <div className="grid2"><Field label="Room number" required><In form={room} set={setRoom} k="number" autoFocus /></Field><Field label="Floor"><In form={room} set={setRoom} k="floor" type="number" /></Field></div>
            {types.error && !types.data
              ? <ErrorBox error={types.error === 'Not Found' ? t('The server needs to be restarted to use room types. Close the black start.bat window and run start.bat again.') : types.error} retry={types.reload} />
              : <ChipPicker required label="Type" options={typeList} value={room.type} onChange={pickType} endpoint="/room-types" extra={{ rate: Number(room.rate) || 0 }} onCreated={() => types.reload(true)} placeholder="New room type (e.g. Penthouse)" />}
            <Field label="Rate per night" hint="Filled in from the room type - change it if this room is different"><In form={room} set={setRoom} k="rate" type="number" /></Field>
          </div>
        </Modal>
      )}
      {table && (
        <Modal title={table.id ? t('Edit table') : t('Add table')} onClose={() => setTable(null)} footer={<><button className="btn" onClick={() => setTable(null)}>{t('Cancel')}</button><button className="btn primary" disabled={!table.name.trim()} onClick={saveTable}>{t('Save')}</button></>}>
          <div className="form"><Field label="Table name" required><In form={table} set={setTable} k="name" autoFocus /></Field><Field label="Seats"><In form={table} set={setTable} k="seats" type="number" /></Field></div>
        </Modal>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ staff
function Staff() {
  const { t } = useT()
  const run = useRun()
  const { data, error, loading, reload } = useLoad(() => api.get('/users'), [])
  const [u, setU] = useState(null)
  const save = async () => {
    const body = { name: u.name, username: u.username, password: u.password || null, role: u.role, active: u.active }
    if (await run(() => (u.id ? api.put('/users/' + u.id, body) : api.post('/users', body)), 'Saved')) { setU(null); reload(true) }
  }
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  return (
    <div className="col" style={{ maxWidth: 760 }}>
      <div className="alert">{t('Change the starter passwords before real use. Each staff member should have their own login.')}</div>
      <button className="btn primary" onClick={() => setU({ name: '', username: '', password: '', role: 'waiter', active: true })}><Icon name="plus" /> {t('Add staff')}</button>
      {data.map((x) => (
        <div key={x.id} className="card row nowrap">
          <Icon name="user" /><div style={{ flex: 1 }}><b>{x.name}</b> <span className="muted">@{x.username}</span></div>
          <Badge kind={x.active ? 'ok' : 'bad'}>{t(x.role)}{!x.active ? ` · ${t('disabled')}` : ''}</Badge>
          <button className="btn sm icon" onClick={() => setU({ ...x, password: '' })} aria-label={t('Edit')}><Icon name="edit" /></button>
        </div>
      ))}
      {u && (
        <Modal title={u.id ? t('Edit staff') : t('Add staff')} onClose={() => setU(null)} footer={<><button className="btn" onClick={() => setU(null)}>{t('Cancel')}</button><button className="btn primary" disabled={!u.name.trim() || !u.username.trim() || (!u.id && (u.password || '').length < 4)} onClick={save}>{t('Save')}</button></>}>
          <div className="form">
            <Field label="Full name" required><In form={u} set={setU} k="name" autoFocus /></Field>
            <Field label="Username (for login)" required><input value={u.username} disabled={!!u.id} onChange={(e) => setU({ ...u, username: e.target.value })} autoCapitalize="none" /></Field>
            <Field required={!u.id} label={u.id ? 'New password (leave empty to keep)' : 'Password'}><input type="text" value={u.password} onChange={(e) => setU({ ...u, password: e.target.value })} /></Field>
            <Field label="Role" required><select value={u.role} onChange={(e) => setU({ ...u, role: e.target.value })}>{ROLES.map(([r, l]) => <option key={r} value={r}>{t(l)}</option>)}</select></Field>
            <label className="check"><input type="checkbox" checked={u.active} onChange={(e) => setU({ ...u, active: e.target.checked })} /> {t('Can log in')}</label>
          </div>
        </Modal>
      )}
    </div>
  )
}

function Backup() {
  const { t } = useT()
  const run = useRun()
  return (
    <div className="card col" style={{ maxWidth: 640 }}>
      <h2>{t('Back up your data')}</h2>
      <p className="muted">{t('Everything (bills, guests, stock) is in one file on the computer running this system. A copy is saved automatically every day. Also download a copy now and then and keep it on a USB drive or Google Drive.')}</p>
      <div><button className="btn primary lg" onClick={() => run(() => api.download('/backup', `apple-backup-${todayISO()}.db`), 'Backup downloaded')}><Icon name="download" /> {t('Download backup now')}</button></div>
    </div>
  )
}
