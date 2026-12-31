import { TERMS } from "@edulink/ui"

export default function TermPicker({ term, year, onTerm, onYear }) {
  return (
    <div className="filters">
      <label className="field"><span>Term</span><select value={term} onChange={(e) => onTerm(e.target.value)}>{TERMS.map((t) => <option key={t}>{t}</option>)}</select></label>
      <label className="field"><span>Year</span><input type="number" value={year} onChange={(e) => onYear(Number(e.target.value))} /></label>
    </div>
  )
}
