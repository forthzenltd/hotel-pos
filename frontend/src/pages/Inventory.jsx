import { Fragment, useMemo, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { adDate, addDays, bsDate, money, num, qty, timeStr, todayISO } from '../format'
import { useT } from '../i18n'
import ChipPicker from '../components/ChipPicker'
import MasterList from '../components/MasterList'
import { Badge, ErrorBox, Field, Icon, In, Loading, Modal, Search, Tabs, nameOf, useLoad, useRun } from '../ui'

const KINDS = { purchase: 'Purchase', sale: 'Used in sale', use: 'Used in kitchen', adjust: 'Stock count', waste: 'Waste', return: 'Returned', opening: 'Opening' }

export default function Inventory() {
  const { t } = useT()
  const [tab, setTab] = useState('stock')
  return (
    <>
      <div className="page-head"><h1>{t('Stock')}</h1></div>
      <Tabs value={tab} onChange={setTab} tabs={[['stock', 'Items'], ['purchases', 'Stock in (purchases)'], ['suppliers', 'Suppliers'], ['lists', 'Categories & units']]}
        help={{
          stock: 'What you have in stock right now. Use Update stock to count, record what the kitchen used, or write off waste. Items at or below the reorder level show a warning.',
          purchases: 'Record goods you bought from a supplier. Saving adds the quantity to stock and updates the cost.',
          suppliers: 'The shops and people you buy from. Choose one when you record a purchase.',
          lists: 'The categories (Food, Drinks...) and units (kg, ltr...) you can pick when creating a stock item.',
        }} />
      {tab === 'stock' && <Items />}
      {tab === 'purchases' && <Purchases />}
      {tab === 'suppliers' && <Suppliers />}
      {tab === 'lists' && <Lists />}
    </>
  )
}

function Items() {
  const { t, lang } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/inventory'), [])
  const meta = useLoad(() => api.get('/stock-meta'), [])
  const cats = meta.data?.categories || []
  const catName = (n) => { const c = cats.find((x) => x.name === n); return lang === 'ne' && c?.name_ne ? c.name_ne : n }
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('all')
  const [low, setLow] = useState(false)
  const [modal, setModal] = useState(null) // {type:'edit'|'adjust'|'moves', item}

  const rows = useMemo(() => (data || []).filter((i) =>
    (cat === 'all' || i.category === cat) && (!low || i.low) &&
    (!q || i.name.toLowerCase().includes(q.toLowerCase()) || (i.name_ne || '').includes(q))), [data, q, cat, low])
  const value = rows.reduce((a, i) => a + i.value, 0)

  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  return (
    <div className="col">
      <div className="row">
        <div style={{ flex: 1, minWidth: 180 }}><Search value={q} onChange={setQ} placeholder="Search stock" /></div>
        <button className="btn primary" onClick={() => setModal({ type: 'edit', item: null })}><Icon name="plus" /> {t('New item')}</button>
      </div>
      <div className="chips">
        <button className={'chip' + (cat === 'all' ? ' active' : '')} onClick={() => setCat('all')}>{t('All')}</button>
        {cats.filter((c) => c.count > 0).map((c) => <button key={c.id} className={'chip' + (cat === c.name ? ' active' : '')} onClick={() => setCat(c.name)}>{catName(c.name)} ({num(c.count)})</button>)}
        <button className={'chip' + (low ? ' active' : '')} onClick={() => setLow(!low)}>⚠ {t('Low stock only')} ({num(data.filter((i) => i.low).length)})</button>
      </div>
      <div className="card flush table-wrap">
        <table className="table">
          <thead><tr><th>{t('Item')}</th><th className="right">{t('In stock')}</th><th className="right hide-sm">{t('Reorder at')}</th><th className="right hide-sm">{t('Cost')}</th><th className="right hide-sm">{t('Value')}</th><th /></tr></thead>
          <tbody>
            {rows.map((i) => (
              <Fragment key={i.id}>
              <tr className={i.last_change ? 'has-sub' : ''}>
                <td><div className="bold">{nameOf(i, lang)}</div><div className="tiny muted">{catName(i.category)}</div></td>
                <td className="right num"><Badge kind={i.stock <= 0 ? 'bad' : i.low ? 'warn' : 'ok'}>{qty(i.stock)} {i.unit}</Badge></td>
                <td className="right num hide-sm">{qty(i.reorder_level)}</td>
                <td className="right num hide-sm">{money(i.cost)}</td>
                <td className="right num hide-sm">{money(i.value, { round: true })}</td>
                <td className="right">
                  <div className="row-actions">
                    <button className="btn sm" onClick={() => setModal({ type: 'adjust', item: i })}>{t('Update stock')}</button>
                    <button className="btn sm ghost icon" onClick={() => setModal({ type: 'moves', item: i })} aria-label={t('History')}>⏱</button>
                    <button className="btn sm ghost icon" onClick={() => setModal({ type: 'edit', item: i })} aria-label={t('Edit')}><Icon name="edit" /></button>
                  </div>
                </td>
              </tr>
              {i.last_change && <tr className="sub"><td colSpan="6"><LastChange c={i.last_change} unit={i.unit} onClick={() => setModal({ type: 'moves', item: i })} /></td></tr>}
              </Fragment>
            ))}
            {rows.length === 0 && <tr><td colSpan="6" className="empty">{t('Nothing found')}</td></tr>}
          </tbody>
          <tfoot><tr><td colSpan="4" className="hide-sm">{t('Stock value (shown items)')}</td><td className="right num hide-sm">{money(value, { round: true })}</td><td className="hide-sm" /></tr></tfoot>
        </table>
      </div>
      {modal?.type === 'edit' && <ItemForm item={modal.item} meta={meta.data} metaError={meta.error} retryMeta={() => meta.reload()} reloadMeta={() => meta.reload(true)} onClose={() => setModal(null)} onDone={() => { setModal(null); reload(true); meta.reload(true) }} />}
      {modal?.type === 'adjust' && <Adjust item={modal.item} onClose={() => setModal(null)} onDone={() => { setModal(null); reload(true) }} />}
      {modal?.type === 'moves' && <Moves item={modal.item} onClose={() => setModal(null)} />}
    </div>
  )
}

/** "Waste −2 btl · Sita · Today 2:10 PM" – who last changed this stock by hand. Tap = full history. */
function LastChange({ c, unit, onClick }) {
  const { t } = useT()
  if (!c) return null
  const day = c.at.slice(0, 10)
  const when = day === todayISO() ? t('Today') : day === addDays(todayISO(), -1) ? t('Yesterday') : bsDate(c.at, { year: false })
  const sign = c.qty > 0 ? '+' : c.qty < 0 ? '−' : ''
  const kind = c.kind === 'waste' ? 'waste' : c.kind === 'use' ? 'use' : 'count'
  return (
    <button type="button" className={'chg ' + kind} onClick={onClick} title={[c.note, t('Last change · tap for history')].filter(Boolean).join(' — ')}>
      <span className="k">{t(kind === 'waste' ? 'Waste' : kind === 'use' ? 'Used in kitchen' : 'Stock count')}</span>
      <b className="num">{sign}{qty(Math.abs(c.qty))} {unit}</b>
      <span className="who">· {c.by || '—'} · {when} {timeStr(c.at)}</span>
    </button>
  )
}

function ItemForm({ item, meta, metaError, retryMeta, reloadMeta, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [f, setF] = useState(item || { name: '', name_ne: '', category: meta?.categories[0]?.name || '', unit: meta?.units[0]?.name || '', reorder_level: 0, cost: 0, opening_stock: 0, active: true })
  const save = async () => {
    const body = { ...f, reorder_level: Number(f.reorder_level) || 0, cost: Number(f.cost) || 0, opening_stock: Number(f.opening_stock) || 0 }
    if (await run(() => (item ? api.put('/inventory/' + item.id, body) : api.post('/inventory', body)), 'Saved')) onDone()
  }
  return (
    <Modal title={item ? t('Edit item') : t('New stock item')} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!f.name.trim() || !f.category || !f.unit} onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <div className="grid2"><Field label="Name" required><In form={f} set={setF} k="name" autoFocus /></Field><Field label="Name in Nepali"><In form={f} set={setF} k="name_ne" /></Field></div>
        {!meta ? (metaError
          ? <div className="col"><ErrorBox error={metaError === 'Not Found' ? t('The server needs to be restarted to use categories and units. Close the black start.bat window and run start.bat again.') : metaError} retry={retryMeta} /></div>
          : <Loading />) : <>
          <ChipPicker required label="Category" options={meta.categories} value={f.category} onChange={(v) => setF({ ...f, category: v })} endpoint="/stock-categories" onCreated={reloadMeta} placeholder="New category name" />
          <ChipPicker required label="Unit" options={meta.units} value={f.unit} onChange={(v) => setF({ ...f, unit: v })} endpoint="/units" onCreated={reloadMeta} placeholder="New unit (e.g. kg)" />
        </>}
        <div className="grid2"><Field label="Cost per unit (Rs)"><In form={f} set={setF} k="cost" type="number" min="0" /></Field><Field label="Reorder when stock is at or below" hint="You will see a warning on the dashboard"><In form={f} set={setF} k="reorder_level" type="number" min="0" /></Field></div>
        {!item && <Field label="Opening stock (what you have now)"><In form={f} set={setF} k="opening_stock" type="number" min="0" /></Field>}
        {item && <label className="check"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} /> {t('Active (untick to hide)')}</label>}
      </div>
    </Modal>
  )
}

const MODE_HELP = {
  count: 'Type what is really on the shelf now. The system corrects the difference.',
  use: 'Stock you took out for cooking. Use this for dishes where the amount changes every time (for example, chicken for momo) and has no fixed recipe.',
  waste: 'Stock thrown away or lost: spoiled, broken or given free.',
  add: 'Stock you found that was never recorded.',
}

function Adjust({ item, onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const [mode, setMode] = useState('')  // nothing pre-selected: the user must choose what happened
  const [v, setV] = useState('')
  const [note, setNote] = useState('')
  const num_ = Number(v)
  const save = async () => {
    const body = mode === 'count' ? { kind: 'adjust', set_to: num_, note } : mode === 'waste' ? { kind: 'waste', qty: num_, note } : mode === 'use' ? { kind: 'use', qty: num_, note } : { kind: 'adjust', qty: num_, note }
    if (await run(() => api.post(`/inventory/${item.id}/adjust`, body), 'Stock updated')) onDone()
  }
  return (
    <Modal title={`${item.name} · ${qty(item.stock)} ${item.unit}`} onClose={onClose} footer={<><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!mode || v === '' || (mode !== 'count' && !(num_ > 0)) || (mode === 'count' && num_ < 0)} onClick={save}>{t('Save')}</button></>}>
      <div className="form">
        <Field required label="What do you want to do?">
          <select value={mode} onChange={(e) => setMode(e.target.value)} autoFocus>
            <option value="">{t('Choose…')}</option>
            {[['count', 'I counted the stock'], ['use', 'Used in kitchen'], ['waste', 'Spoiled / broken / wasted'], ['add', 'Add found stock']].map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}
          </select>
        </Field>
        {mode && <>
          <div className="small muted">{t(MODE_HELP[mode])}</div>
          <Field required label={mode === 'count' ? `Actual quantity now (${item.unit})` : `Quantity (${item.unit})`}>
            <input type="number" inputMode="decimal" value={v} onChange={(e) => setV(e.target.value)} autoFocus />
          </Field>
          {mode === 'count' && v !== '' && <div className="small muted">{t('Difference')}: <b>{qty(num_ - item.stock)} {item.unit}</b></div>}
          <Field label="Reason / note"><input placeholder={mode === 'use' ? t('e.g. lunch rush, momo') : ''} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </>}
      </div>
    </Modal>
  )
}

function Moves({ item, onClose }) {
  const { t } = useT()
  const { data } = useLoad(() => api.get(`/inventory/${item.id}/moves`), [])
  return (
    <Modal wide title={`${item.name} · ${t('History')}`} onClose={onClose}>
      {!data ? <Loading /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>{t('Date')}</th><th>{t('Type')}</th><th className="right">{t('Qty')}</th><th>{t('Note')}</th><th>{t('By')}</th></tr></thead>
          <tbody>{data.map((m) => (
            <tr key={m.id}><td className="nowrap">{bsDate(m.created_at)} <span className="muted tiny">{timeStr(m.created_at)}</span></td><td><Badge kind={m.kind === 'waste' ? 'bad' : m.kind === 'adjust' ? 'info' : m.kind === 'use' ? 'warn' : ''}>{t(KINDS[m.kind] || m.kind)}</Badge></td>
              <td className={'right num bold'} style={{ color: m.qty < 0 ? 'var(--red)' : 'var(--brand-strong)' }}>{m.qty > 0 ? '+' : ''}{qty(m.qty)}</td><td>{m.note}</td><td className="bold">{m.user || '—'}</td></tr>))}</tbody>
        </table></div>
      )}
    </Modal>
  )
}

// ------------------------------------------------------------------ purchases
function Purchases() {
  const { t } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/purchases'), [])
  const [open, setOpen] = useState(false)
  return (
    <div className="col">
      <button className="btn primary lg" onClick={() => setOpen(true)}><Icon name="plus" /> {t('Record new purchase')}</button>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox error={error} retry={reload} />}
      {data?.map((p) => (
        <div key={p.id} className="card">
          <div className="row"><b>{p.supplier || t('No supplier')}</b>{p.invoice_no && <span className="badge">#{p.invoice_no}</span>}<span className="spacer" /><span className="muted small">{bsDate(p.created_at)} · {adDate(p.created_at)}</span></div>
          <div className="small muted mt">{p.lines.map((l) => `${l.name} ${qty(l.qty)}${l.unit}`).join(', ')}</div>
          <div className="row mt"><b className="num">{money(p.total)}</b>{p.paid < p.total && <Badge kind="warn">{t('Unpaid')} {money(p.total - p.paid)}</Badge>}</div>
        </div>
      ))}
      {data?.length === 0 && <div className="empty">{t('No purchases recorded yet')}</div>}
      {open && <PurchaseForm onClose={() => setOpen(false)} onDone={() => { setOpen(false); reload(true) }} />}
    </div>
  )
}

function PurchaseForm({ onClose, onDone }) {
  const { t } = useT()
  const run = useRun()
  const { data: items } = useLoad(() => api.get('/inventory'), [])
  const { data: sups } = useLoad(() => api.get('/suppliers'), [])
  const [h, setH] = useState({ supplier_id: '', invoice_no: '', paid: '' })
  const [lines, setLines] = useState([{ item_id: '', qty: '', unit_cost: '' }])
  const total = lines.reduce((a, l) => a + (Number(l.qty) || 0) * (Number(l.unit_cost) || 0), 0)
  const upd = (i, patch) => setLines(lines.map((l, k) => (k === i ? { ...l, ...patch } : l)))
  const pick = (i, id) => { const it = items.find((x) => x.id === Number(id)); upd(i, { item_id: id, unit_cost: it ? it.cost : '' }) }
  const valid = lines.every((l) => l.item_id && Number(l.qty) > 0 && l.unit_cost !== '')
  const save = async () => {
    const body = { supplier_id: h.supplier_id ? Number(h.supplier_id) : null, invoice_no: h.invoice_no, paid: h.paid === '' ? total : Number(h.paid),
      lines: lines.map((l) => ({ item_id: Number(l.item_id), qty: Number(l.qty), unit_cost: Number(l.unit_cost) })) }
    if (await run(() => api.post('/purchases', body), 'Stock added')) onDone()
  }
  return (
    <Modal wide title={t('Record purchase (stock in)')} onClose={onClose} footer={<><b className="num" style={{ marginRight: 'auto' }}>{t('Total')}: {money(total)}</b><button className="btn" onClick={onClose}>{t('Cancel')}</button><button className="btn primary" disabled={!valid} onClick={save}>{t('Add to stock')}</button></>}>
      {!items ? <Loading /> : (
        <div className="form">
          <div className="grid3">
            <Field label="Supplier"><select value={h.supplier_id} onChange={(e) => setH({ ...h, supplier_id: e.target.value })}><option value="">—</option>{sups?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
            <Field label="Supplier bill no."><In form={h} set={setH} k="invoice_no" /></Field>
            <Field label="Amount paid" hint="Leave empty if fully paid"><In form={h} set={setH} k="paid" type="number" min="0" /></Field>
          </div>
          {lines.map((l, i) => {
            const it = items.find((x) => x.id === Number(l.item_id))
            return (
              <div key={i} className="row nowrap" style={{ alignItems: 'flex-end' }}>
                <Field required={i === 0} label={i === 0 ? 'Item' : ''}><select value={l.item_id} onChange={(e) => pick(i, e.target.value)}><option value="">{t('Choose item')}</option>{items.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}</select></Field>
                <Field required={i === 0} label={i === 0 ? `Qty${it ? ' (' + it.unit + ')' : ''}` : ''}><input type="number" inputMode="decimal" value={l.qty} onChange={(e) => upd(i, { qty: e.target.value })} style={{ minWidth: 70 }} /></Field>
                <Field required={i === 0} label={i === 0 ? 'Cost each' : ''}><input type="number" inputMode="decimal" value={l.unit_cost} onChange={(e) => upd(i, { unit_cost: e.target.value })} style={{ minWidth: 80 }} /></Field>
                <button className="btn sm icon" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, k) => k !== i))} aria-label={t('Remove')}><Icon name="x" /></button>
              </div>
            )
          })}
          <button className="btn sm" onClick={() => setLines([...lines, { item_id: '', qty: '', unit_cost: '' }])}><Icon name="plus" /> {t('Add another item')}</button>
        </div>
      )}
    </Modal>
  )
}

// ------------------------------------------------------------------ suppliers
function Suppliers() {
  const { t } = useT()
  const run = useRun()
  const { data, error, loading, reload } = useLoad(() => api.get('/suppliers'), [])
  const [edit, setEdit] = useState(null)
  const save = async () => {
    if (await run(() => (edit.id ? api.put('/suppliers/' + edit.id, edit) : api.post('/suppliers', edit)), 'Saved')) { setEdit(null); reload(true) }
  }
  return (
    <div className="col">
      <button className="btn primary" onClick={() => setEdit({ name: '', phone: '', address: '', pan: '' })}><Icon name="plus" /> {t('New supplier')}</button>
      {loading && !data && <Loading />}
      {error && !data && <ErrorBox error={error} retry={reload} />}
      {data?.map((s) => (
        <div key={s.id} className="card row nowrap">
          <div style={{ flex: 1 }}><b>{s.name}</b><div className="small muted">{[s.phone, s.address, s.pan && `PAN ${s.pan}`].filter(Boolean).join(' · ')}</div></div>
          {s.phone && <a className="btn sm" href={'tel:' + s.phone}>{t('Call')}</a>}
          <button className="btn sm icon" onClick={() => setEdit(s)} aria-label={t('Edit')}><Icon name="edit" /></button>
        </div>
      ))}
      {edit && (
        <Modal title={edit.id ? t('Edit supplier') : t('New supplier')} onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>{t('Cancel')}</button><button className="btn primary" disabled={!edit.name.trim()} onClick={save}>{t('Save')}</button></>}>
          <div className="form">
            <Field label="Name" required><In form={edit} set={setEdit} k="name" autoFocus /></Field>
            <div className="grid2"><Field label="Phone"><In form={edit} set={setEdit} k="phone" /></Field><Field label="PAN"><In form={edit} set={setEdit} k="pan" /></Field></div>
            <Field label="Address"><In form={edit} set={setEdit} k="address" /></Field>
          </div>
        </Modal>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ categories & units (managed lists)
function Lists() {
  const { t } = useT()
  const { data, error, loading, reload } = useLoad(() => api.get('/stock-meta'), [])
  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox error={error} retry={reload} />
  return (
    <div className="col">
      <div className="alert" style={{ background: 'var(--surface-2)', color: 'var(--ink)' }}>
        {t('Create categories and units here once, then just tap them when adding stock items. Menu categories (Momo, Drinks…) are separate – see Settings → Menu.')}
      </div>
      <div className="grid2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 340px), 1fr))', alignItems: 'start' }}>
        <MasterList title="Stock categories" noun="category" addLabel="Add category" endpoint="/stock-categories" items={data.categories} onChange={() => reload(true)} />
        <MasterList title="Units" noun="unit" addLabel="Add unit" endpoint="/units" items={data.units} onChange={() => reload(true)} />
      </div>
    </div>
  )
}
