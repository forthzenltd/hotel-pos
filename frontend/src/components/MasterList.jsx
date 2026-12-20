// A small managed list (stock categories, units, room types...): add, rename, delete. Deleting is blocked while in use.
import { useState } from 'react'
import { api } from '../api'
import { money, num } from '../format'
import { useT } from '../i18n'
import { Badge, Field, Icon, In, Modal, useRun } from '../ui'

export default function MasterList({
  title, noun, addLabel, endpoint, items, onChange,
  used = ['item', 'items'],            // how to count what uses an entry: "3 items" / "1 room"
  renameHint = 'Renaming also updates the {n} stock items that use it.',
  withRate = false,                    // room types carry a usual rate per night
  withPrice = false,                   // quick room charges carry a usual price each (and are never "in use")
}) {
  const { t } = useT()
  const run = useRun()
  const [edit, setEdit] = useState(null)
  const save = async () => {
    const body = { name: edit.name, name_ne: edit.name_ne || '', ...(withRate ? { rate: Number(edit.rate) || 0 } : {}), ...(withPrice ? { price: Number(edit.price) || 0 } : {}) }
    if (await run(() => (edit.id ? api.put(`${endpoint}/${edit.id}`, body) : api.post(endpoint, body)), 'Saved')) { setEdit(null); onChange() }
  }
  const remove = async (m) => {
    if (!window.confirm(t('Delete "{name}"?', { name: m.name }))) return
    if (await run(() => api.del(`${endpoint}/${m.id}`), 'Deleted')) onChange()
  }
  return (
    <section className="card">
      <div className="card-head"><h2>{t(title)}</h2><span className="spacer" />
        <button className="btn sm primary" onClick={() => setEdit({ name: '', name_ne: '', rate: '', price: '' })}><Icon name="plus" /> {t(addLabel)}</button></div>
      {items.map((m) => (
        <div className="list-row" key={m.id}>
          <div style={{ minWidth: 0, flex: 1 }}>
            <span className="bold">{m.name}</span>{m.name_ne && <span className="muted"> · {m.name_ne}</span>}
            {withRate && <div className="tiny muted num">{m.rate > 0 ? `${money(m.rate, { round: true })} / ${t('night')}` : t('No usual rate')}</div>}
            {withPrice && <div className="tiny muted num">{m.price > 0 ? `${money(m.price, { round: true })} ${t('each')}` : t('No usual price')}</div>}
          </div>
          {m.count !== undefined && <Badge kind={m.count ? 'info' : ''}>{m.count ? `${num(m.count)} ${t(m.count === 1 ? used[0] : used[1])}` : t('Not used')}</Badge>}
          <button className="btn sm ghost icon" onClick={() => setEdit(m)} aria-label={t('Edit')}><Icon name="edit" /></button>
          <button className="btn sm ghost icon" disabled={m.count > 0} title={m.count ? t('In use – cannot delete') : t('Delete')} onClick={() => remove(m)} aria-label={t('Delete')}><Icon name="trash" /></button>
        </div>
      ))}
      {items.length === 0 && <div className="empty">{t('Nothing here yet')}</div>}
      {edit && (
        <Modal title={edit.id ? t(`Edit ${noun}`) : t(addLabel)} onClose={() => setEdit(null)} footer={<><button className="btn" onClick={() => setEdit(null)}>{t('Cancel')}</button><button className="btn primary" disabled={!edit.name.trim()} onClick={save}>{t('Save')}</button></>}>
          <div className="form">
            <Field label="Name" required><In form={edit} set={setEdit} k="name" autoFocus /></Field>
            <Field label="Name in Nepali"><In form={edit} set={setEdit} k="name_ne" /></Field>
            {withRate && <Field label="Usual rate per night (Rs)" hint="Filled in automatically when you add a room of this type"><In form={edit} set={setEdit} k="rate" type="number" min="0" /></Field>}
            {withPrice && <Field label="Usual price each (Rs, before tax)" hint="Filled in when staff tap this charge on a room bill. They can still change it."><In form={edit} set={setEdit} k="price" type="number" min="0" /></Field>}
            {edit.id && edit.count > 0 && <div className="small muted">{t(renameHint, { n: edit.count })}</div>}
          </div>
        </Modal>
      )}
    </section>
  )
}
