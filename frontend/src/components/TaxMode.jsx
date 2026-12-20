// "Are you VAT registered or PAN only?" – chosen in Settings -> Business & tax.
import { useT } from '../i18n'

const OPTIONS = [
  ['vat', 'VAT registered', ['I have a VAT number', 'Bills show VAT and are called "Tax Invoice"', 'You get a VAT sales register for filing']],
  ['pan', 'PAN registered only (no VAT)', ['I only have a PAN number', 'No VAT is charged or shown anywhere', 'Bills are plain "Invoice" with your PAN']],
]

export function TaxModeCards({ value, onChange }) {
  const { t } = useT()
  return (
    <div className="choices" role="radiogroup" aria-label={t('Registration type')}>
      {OPTIONS.map(([k, title, points]) => (
        <button key={k} type="button" role="radio" aria-checked={value === k} className={'choice' + (value === k ? ' on' : '')} onClick={() => onChange(k)}>
          <span className="ttl"><span className="radio" />{t(title)}</span>
          <ul>{points.map((p) => <li key={p}>{t(p)}</li>)}</ul>
        </button>
      ))}
    </div>
  )
}
