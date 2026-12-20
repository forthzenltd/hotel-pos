// Stacked column chart (SVG, no library). Thin bars, rounded data-ends, 2px gap between segments,
// hover tooltip per column, and an equivalent table view for accessibility.
import { useEffect, useRef, useState } from 'react'
import { num } from '../format'
import { useT } from '../i18n'

function niceMax(v) {
  if (v <= 0) return 1000
  const p = 10 ** Math.floor(Math.log10(v))
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p
  return 10 * p
}

export default function StackedBars({ data, series, xLabel, total }) {
  const { t } = useT()
  const wrap = useRef(null)
  const [w, setW] = useState(600)
  const [hover, setHover] = useState(null)
  const [table, setTable] = useState(false)

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, e.contentRect.width)))
    if (wrap.current) ro.observe(wrap.current)
    return () => ro.disconnect()
  }, [])

  const H = 230, L = 56, R = 8, T = 10, B = 28
  const iw = w - L - R, ih = H - T - B
  const max = niceMax(Math.max(...data.map(total), 0))
  const ticks = [0, 1, 2, 3, 4].map((i) => (max / 4) * i)
  const slot = iw / data.length
  const bw = Math.min(46, slot * 0.56)
  const y = (v) => T + ih - (v / max) * ih
  const R4 = 4

  return (
    <div className="viz-root">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div className="legend">
          {series.map((s) => <span key={s.key}><i style={{ background: s.color }} />{t(s.label)}</span>)}
        </div>
        <button className="btn sm ghost" onClick={() => setTable(!table)}>{table ? t('Show chart') : t('Show as table')}</button>
      </div>

      {table ? (
        <div className="table-wrap mt">
          <table className="table">
            <thead><tr><th>{t('Date')}</th>{series.map((s) => <th key={s.key} className="right">{t(s.label)}</th>)}<th className="right">{t('Total')}</th></tr></thead>
            <tbody>
              {data.map((d, i) => (
                <tr key={i}><td>{xLabel(d)}</td>{series.map((s) => <td key={s.key} className="right num">{num(d[s.key])}</td>)}<td className="right num bold">{num(total(d))}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={wrap} style={{ position: 'relative', marginTop: 8 }}>
          <svg width={w} height={H} role="img" aria-label={t('Sales for the last 7 days')} onMouseLeave={() => setHover(null)}>
            {ticks.map((v, i) => (
              <g key={i}>
                <line x1={L} x2={w - R} y1={y(v)} y2={y(v)} stroke="var(--line)" strokeWidth="1" />
                <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{num(v)}</text>
              </g>
            ))}
            {data.map((d, i) => {
              const cx = L + slot * i + slot / 2
              let acc = 0
              const segs = series.map((s) => { const v = d[s.key] || 0; const seg = { s, y0: acc, v }; acc += v; return seg }).filter((g) => g.v > 0)
              return (
                <g key={i}>
                  {segs.map((g, k) => {
                    const top = y(g.y0 + g.v), bot = y(g.y0)
                    const h = Math.max(0, bot - top - (k > 0 ? 2 : 0)) // 2px surface gap between segments
                    const isTop = k === segs.length - 1
                    const x = cx - bw / 2, yy = top, r = Math.min(R4, h / 2, bw / 2)
                    const path = isTop
                      ? `M${x},${yy + h} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + bw - r} Q${x + bw},${yy} ${x + bw},${yy + r} V${yy + h} Z`
                      : `M${x},${yy} H${x + bw} V${yy + h} H${x} Z`
                    return <path key={g.s.key} d={path} fill={g.s.color} opacity={hover == null || hover === i ? 1 : 0.55} />
                  })}
                  <text x={cx} y={H - 8} textAnchor="middle" fontSize="11.5" fill="var(--muted)">{xLabel(d, false, slot < 84)}</text>
                  <rect x={L + slot * i} y={T} width={slot} height={ih + B} fill="transparent" onMouseEnter={() => setHover(i)} onTouchStart={() => setHover(i)} />
                </g>
              )
            })}
          </svg>
          {hover != null && (
            <div className="tip" style={{ left: Math.min(Math.max(L + slot * hover + slot / 2, 80), w - 80), top: y(total(data[hover])) - 6 }}>
              <div className="bold">{xLabel(data[hover], true)}</div>
              {series.map((s) => (
                <div key={s.key} className="row nowrap tight" style={{ justifyContent: 'space-between' }}>
                  <span><i style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 2, background: s.color, marginRight: 6 }} />{t(s.label)}</span>
                  <span className="num">{num(data[hover][s.key])}</span>
                </div>
              ))}
              <div className="row nowrap tight bold" style={{ justifyContent: 'space-between', borderTop: '1px solid var(--line)', marginTop: 4, paddingTop: 4 }}>
                <span>{t('Total')}</span><span className="num">{num(total(data[hover]))}</span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
