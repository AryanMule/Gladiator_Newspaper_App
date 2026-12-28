import React, {useEffect, useRef, useState} from 'react'
import {X} from 'lucide-react'
import {useAuth} from '../auth'
import {number, explain} from './FrontPage'
import sourceUrl from './sourceUrl'

export default function SourceDialog({metric, initial, query, close, paper}) {
  const dialog = useRef(null)
  const ref = metric.coverage_source || metric.source
  const {api} = useAuth()
  const {ids, file} = ref
  const edition=paper.editions.find(e=>e.edition===ref.edition)
  const [filter, setFilter]=useState('')
  const [index, setIndex] = useState(initial)
  const [record, setRecord] = useState(null)
  const [error,setError] = useState('')
  useEffect(()=>{dialog.current.showModal()},[])
  useEffect(()=>{
    const request = new AbortController()
    setRecord(null)
    setError('')
    api(sourceUrl(ref,index,query), {signal:request.signal})
      .then(setRecord).catch(e=>{if (!request.signal.aborted) setError(e.message)})
    return ()=>request.abort()
  },[index,query,ref,api])
  const fields=Object.entries(record||{}).filter(([name,value])=>
    (name.replaceAll('_',' ')+' '+(value??'N/A')).toLowerCase().includes(filter.toLowerCase().trim()))
  return <dialog className="sourceDialog" ref={dialog} aria-label="Source records" onCancel={close}>
    <button className="close" aria-label="Close source" onClick={close}><X/></button>
    <div className="label red">{metric.priority?metric.priority+' priority · Attention details':'Source records'}</div><h2>{metric.label}</h2>
    <div className="explain">
      <strong>{ref.edition} week {metric.value!=null && ' · '+(metric.formatted || number(metric))}</strong>
      <p>{metric.sprint||metric.grain==='snapshot' && 'Snapshot · '+paper.as_of ||
        (edition && edition.start+' – '+edition.end+' UTC')}{paper.team_key && ' · '+paper.team_key}</p>
      <p>{explain(metric)}</p>
      {metric.status && metric.status!=='OK' && <p>{metric.status}</p>}
      {metric.priority && <p>Review the supporting records below to see which items triggered the rule.</p>}
      {metric.coverage_source && <p>No records matched the rule. These records establish coverage.</p>}
    </div>
    <p>{file}</p><code>{ref.sheets[index]} · {ref.view}</code>
    <nav><button disabled={!index} onClick={()=>setIndex(index-1)}>Previous</button>
      <select aria-label="Source record" value={index} onChange={e=>setIndex(Number(e.target.value))}>
        {ids.map((id,i)=><option key={i} value={i}>Row {id} · {i+1} of {ids.length}</option>)}
      </select>
      <button disabled={index===ids.length-1} onClick={()=>setIndex(index+1)}>Next</button>
    </nav>
    <input className="sourceFind" type="search" placeholder="Find a field or value in this record" aria-label="Filter record fields" value={filter} onChange={e=>setFilter(e.target.value)}/>
    {record && !fields.length && <p>No matching fields.</p>}
    {error ? <p role="alert">{error}</p> : record ? <dl>{fields.map(([k,v])=><div key={k}><dt>{k.replaceAll('_',' ')}</dt><dd>{v??'N/A'}</dd></div>)}</dl> : <p>Loading record…</p>}
  </dialog>
}

