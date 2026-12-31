import PageToolbar from "./PageToolbar.jsx"

/** Heading plus the page's top-bar controls: search, one filter, one main action. */
export default function Page({ title, subtitle, search, onSearch, searchLabel, filter, action, children }) {
  return (
    <div className="page">
      {(onSearch || filter || action) && (
        <PageToolbar>
          {onSearch && <input type="search" className="shell__search" aria-label={searchLabel || "Search"} placeholder={searchLabel || "Search"} value={search} onChange={(e) => onSearch(e.target.value)} />}
          {filter && <select className="toolbar__filter" aria-label={filter.label} value={filter.value} onChange={(e) => filter.onChange(e.target.value)}>
            {filter.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>}
          <span className="toolbar__spacer" />
          {action && <button type="button" className="btn" onClick={action.onClick} disabled={action.disabled}>{action.label}</button>}
        </PageToolbar>
      )}
      <header>
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </header>
      {children}
    </div>
  )
}
