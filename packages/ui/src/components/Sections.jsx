/** Switches between views of one page's content (not API operations). */
export default function Sections({ label, items, value, onChange }) {
  return (
    <div className="sections" role="group" aria-label={label}>
      {items.map((item) => (
        <button key={item.value} type="button" aria-pressed={value === item.value} className="sections__item" onClick={() => onChange(item.value)}>{item.label}</button>
      ))}
    </div>
  )
}
