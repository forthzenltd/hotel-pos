import { useState } from 'react'
import { api } from '../api'
import { money } from '../format'
import { Badge, Field, Loading, Modal, Tabs, useLoad, useRun } from '../ui'

export default function Salary() {
  const [tab, setTab] = useState('attendance')
  return (
    <>
      <div className="page-head"><h1>Attendance & Payroll</h1></div>
      <Tabs value={tab} onChange={setTab} tabs={[
        ['attendance', 'Attendance'],
        ['employees', 'Employees & Settings'],
        ['payroll', 'Payroll'],
      ]} />
      {tab === 'attendance' && <Attendance />}
      {tab === 'employees' && <Employees />}
      {tab === 'payroll' && <Payroll />}
    </>
  )
}

function Attendance() {
  const { data: rows, loading, error, reload } = useLoad(() => api.get('/payroll/attendance'), [])
  const { data: employees } = useLoad(() => api.get('/payroll/employees'), [])
  const run = useRun()
  const [csvText, setCsvText] = useState('')
  const [preview, setPreview] = useState(null)
  const [filename, setFilename] = useState('')
  const previewCsv = async () => {
    if (!csvText) return
    const r = await run(() => api.post('/payroll/attendance/import', { csv_text: csvText, filename, commit: false }), 'CSV checked')
    setPreview(r)
  }
  const importCsv = async () => {
    if (!csvText) return
    const r = await run(() => api.post('/payroll/attendance/import', { csv_text: csvText, filename, commit: true }), 'Attendance imported')
    setPreview(r)
    reload(true)
  }
  if (loading && !rows) return <Loading />
  return (
    <div className="col">
      <section className="card form">
        <h2 className="sec">Import attendance CSV</h2>
        <p className="sec-sub">Columns: Employee ID, Employee Name, Date, Check-in Time, Check-out Time</p>
        <Field label="CSV file">
          <input type="file" accept=".csv,text/csv" onChange={(e) => {
            const f = e.target.files?.[0]
            if (!f) return
            setFilename(f.name)
            f.text().then(setCsvText)
          }} />
        </Field>
        <div className="row"><button className="btn" disabled={!csvText} onClick={previewCsv}>Review import</button><button className="btn primary" disabled={!csvText} onClick={importCsv}>Import valid records</button></div>
        {preview && <div className="card" style={{ background: 'var(--surface-2)' }}>
          <b>{preview.summary.ok} valid · {preview.summary.bad} invalid · {preview.summary.committed ? 'Committed' : 'Preview only'}</b>
          <div className="table-wrap"><table className="table"><thead><tr><th>Line</th><th>Employee</th><th>Date</th><th>Hours</th><th>Result</th></tr></thead><tbody>
            {preview.rows.map((r) => <tr key={r.line}><td>{r.line}</td><td>{r.employee}</td><td>{r.date}</td><td>{r.hours}</td><td>{r.ok ? <Badge>{r.message || 'Valid'}</Badge> : <Badge kind="bad">{r.message}</Badge>}</td></tr>)}
          </tbody></table></div>
        </div>}
      </section>
      <section className="card flush">
        <div className="card-head"><h2>Attendance records</h2><button className="btn sm" onClick={() => api.download('/payroll/attendance/export', 'attendance.csv')}>Download CSV</button></div>
        {error ? <div className="empty">Unable to load attendance</div> : <div className="table-wrap"><table className="table"><thead><tr><th>Employee</th><th>Date</th><th>Check-in</th><th>Check-out</th><th>Hours</th><th>Status</th></tr></thead><tbody>
          {(rows || []).map((r) => <tr key={r.id}><td><b>{r.code}</b> · {r.employee}</td><td>{r.work_date}</td><td>{r.check_in}</td><td>{r.check_out}</td><td>{r.hours}</td><td><Badge kind={r.kind === 'full' ? 'ok' : r.kind === 'incomplete' ? 'bad' : ''}>{r.kind}</Badge></td></tr>)}
          {!rows?.length && <tr><td colSpan="6" className="empty">No attendance records</td></tr>}
        </tbody></table></div>}
      </section>
    </div>
  )
}

function Employees() {
  const { data, loading, reload } = useLoad(() => api.get('/payroll/employees'), [])
  const { data: meta, reload: reloadMeta } = useLoad(() => api.get('/payroll/meta'), [])
  const [edit, setEdit] = useState(null)
  const run = useRun()
  if (loading) return <Loading />
  const saveSettings = async (patch) => {
    if (await run(() => api.put('/payroll/settings', patch), 'Payroll settings saved')) reloadMeta()
  }
  const settings = meta?.settings || {}
  const weekly = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
  const selected = new Set((settings.weekly_off || '').split(',').filter(Boolean).map(Number))
  return (
    <div className="col">
      <section className="card flush">
        <div className="card-head"><h2>Employees</h2><button className="btn primary" onClick={() => setEdit({ code: '', name: '', designation: '', monthly_salary: 0, required_daily_hours: 6, track_attendance: true, active: true })}>Add employee</button></div>
        <div className="table-wrap"><table className="table"><thead><tr><th>ID</th><th>Name</th><th>Role</th><th>Monthly salary</th><th>Daily hours</th><th>Status</th></tr></thead><tbody>
          {(data || []).map((e) => <tr key={e.id} className="click" onClick={() => setEdit(e)}><td>{e.code}</td><td className="bold">{e.name}</td><td>{e.designation}</td><td>{money(e.monthly_salary)}</td><td>{e.required_daily_hours}</td><td><Badge kind={e.active ? 'ok' : 'bad'}>{e.active ? 'Active' : 'Inactive'}</Badge></td></tr>)}
        </tbody></table></div>
      </section>
      <section className="card form">
        <h2 className="sec">Payroll settings</h2>
        <label className="check"><input type="checkbox" checked={settings.use_attendance === '1'} onChange={(e) => saveSettings({ use_attendance: e.target.checked ? '1' : '0' })} /> Pay follows check-in / check-out records</label>
        <label className="check"><input type="checkbox" checked={settings.paid_weekly_off === '1'} onChange={(e) => saveSettings({ paid_weekly_off: e.target.checked ? '1' : '0' })} /> Pay weekly off hours</label>
        <Field label="Full day hours"><input type="number" value={settings.full_day_hours || '6'} onChange={(e) => settings.full_day_hours = e.target.value} onBlur={(e) => saveSettings({ full_day_hours: e.target.value })} /></Field>
        <Field label="Half day hours"><input type="number" value={settings.half_day_hours || '3'} onChange={(e) => settings.half_day_hours = e.target.value} onBlur={(e) => saveSettings({ half_day_hours: e.target.value })} /></Field>
        <div className="label">Weekly off days</div>
        <div className="chips">{weekly.map((name, i) => <button key={name} type="button" className={'chip' + (selected.has(i) ? ' active' : '')} onClick={() => {
          const next = new Set(selected); next.has(i) ? next.delete(i) : next.add(i)
          saveSettings({ weekly_off: [...next].sort().join(',') })
        }}>{name}</button>)}</div>
      </section>
      {edit && <EmployeeForm employee={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); reload() }} />}
    </div>
  )
}

function EmployeeForm({ employee, onClose, onDone }) {
  const [f, setF] = useState(employee)
  const run = useRun()
  const save = async () => {
    const body = { ...f, monthly_salary: Number(f.monthly_salary), required_daily_hours: Number(f.required_daily_hours) }
    if (await run(() => f.id ? api.put('/payroll/employees/' + f.id, body) : api.post('/payroll/employees', body), 'Employee saved')) onDone()
  }
  return <Modal title={f.id ? 'Edit employee' : 'Add employee'} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" onClick={save}>Save</button></>}>
    <div className="form">
      <div className="grid2"><Field label="Employee ID" required><input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /></Field><Field label="Employee name" required><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field></div>
      <div className="grid2"><Field label="Designation"><input value={f.designation || ''} onChange={(e) => setF({ ...f, designation: e.target.value })} /></Field><Field label="Monthly salary (NPR)"><input type="number" value={f.monthly_salary || 0} onChange={(e) => setF({ ...f, monthly_salary: e.target.value })} /></Field></div>
      <Field label="Required daily working hours"><input type="number" step="0.5" value={f.required_daily_hours || 6} onChange={(e) => setF({ ...f, required_daily_hours: e.target.value })} /></Field>
      <label className="check"><input type="checkbox" checked={!!f.track_attendance} onChange={(e) => setF({ ...f, track_attendance: e.target.checked })} /> Pay follows attendance for this employee</label>
      <label className="check"><input type="checkbox" checked={!!f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} /> Active</label>
    </div>
  </Modal>
}

function Payroll() {
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7))
  const [runId, setRunId] = useState(null)
  const [runDetail, setRunDetail] = useState(null)
  const run = useRun()
  const { data: runs, reload } = useLoad(() => api.get('/payroll/runs'), [])
  const create = async () => {
    const [y, m] = month.split('-').map(Number)
    const last = new Date(y, m, 0).getDate()
    const r = await run(() => api.post('/payroll/runs', { label: month, period_start: `${month}-01`, period_end: `${month}-${String(last).padStart(2, '0')}` }), 'Payroll calculated')
    setRunId(r.id)
    setRunDetail(r)
    reload(true)
  }
  const selected = runDetail || (runs || []).find((r) => r.id === runId) || (runs || []).find((r) => r.period_start?.startsWith(month))
  const detail = selected?.lines ? selected : null
  return (
    <div className="col">
      <section className="card form">
        <div className="grid2"><Field label="Payroll month"><input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></Field><div className="row" style={{ alignItems: 'end' }}><button className="btn primary" onClick={create}>Calculate payroll</button></div></div>
      </section>
      {detail && <section className="card flush">
        <div className="card-head"><h2>Monthly payroll</h2><button className="btn sm" onClick={() => api.download(`/payroll/runs/${detail.id}/export`, `payroll-${month}.csv`)}>Download CSV</button></div>
        <div className="table-wrap"><table className="table"><thead><tr><th>Employee</th><th>Monthly Salary</th><th>Hourly Rate</th><th>Actual Hours</th><th>Weekly Off Hours</th><th>Total Paid Hours</th><th>Final Salary</th></tr></thead><tbody>
          {detail.lines.map((ln) => {
            const p = ln.detail?.attendance_pay || {}
            return <tr key={ln.id}><td><b>{ln.employee_name}</b></td><td>{money(p.monthly_salary || 0)}</td><td>{money(p.hourly_rate || 0)}</td><td>{p.actual_working_hours || 0}</td><td>{p.paid_weekly_off_hours || 0}</td><td>{p.total_paid_hours || 0}</td><td className="bold">{money(p.final_salary || ln.gross)}</td></tr>
          })}
        </tbody></table></div>
      </section>}
    </div>
  )
}
