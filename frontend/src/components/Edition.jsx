import React from 'react'
import {BookOpen} from 'lucide-react'
import {fmt, Metric, Alerts} from './FrontPage'
import Upcoming from './Upcoming'

function headline(lead, fallback) {
  if (!lead) return fallback
  const n = lead.value
  const plural = n===1 ? '' : 's'
  switch (lead.label) {
    case 'Open items due': return n===1 ? '1 open item targeted for next week' : n+' open items with target dates next week'
    case 'Items completed': return n+' work item'+plural+' completed'
    case 'In progress (snapshot)': return n+' work item'+plural+' in progress'
    case 'PRs opened': return n+' pull request'+plural+' opened'
    case 'PRs merged': return n+' pull request'+plural+' merged'
    default: return fallback
  }
}

export default function Edition({edition:e, show, query}) {
  const metrics = e.metrics.filter(m=>m.grain!=='sprint')
  const lead = metrics.find(m=>m.value!==null)
  const rest = metrics.filter(m=>m!==lead)
  const missing = rest.filter(m=>m.value===null)
  const available = rest.filter(m=>m.value!==null)
  return <article className={e.edition.toLowerCase()}>
    <div className="sectionhead"><h2>{e.edition} week</h2><time>{fmt(e.start)} – {fmt(e.end)}</time></div>
    <h3>{lead ? <button onClick={()=>show(lead)} title="View headline source">{headline(lead,e.headline)} <BookOpen size={16}/></button> : 'No data for this period'}</h3>
    {lead && lead.status!=='OK' && <small className="stale">{lead.status}</small>}
    {lead && e.edition==='Next' && <Upcoming lead={lead} query={query} show={show}/>}
    {available.slice(0,3).map(m=><Metric key={m.label} metric={m} show={show}/>)}
    {available.length>3 && <details className="more"><summary>More figures</summary>
      {available.slice(3).map(m=><Metric key={m.label} metric={m} show={show}/>)}</details>}
    <Alerts items={e.attention} show={show}/>
    {missing.length>0 && <details className="more"><summary>Data availability</summary>
      {missing.map(m=><Metric key={m.label} metric={m} show={show}/>)}</details>}
  </article>
}

