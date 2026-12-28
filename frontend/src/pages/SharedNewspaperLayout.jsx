import ReaderTools from "../components/ReaderTools"
import RoleDesk from "../components/RoleDesk"
import React, {useState, useEffect} from 'react'
import {useSearchParams, Link} from 'react-router-dom'
import {LockKeyhole, BookOpen} from 'lucide-react'
import {home, useAuth} from '../auth'

import {FrontPage, Comparison, Sprint} from '../components/FrontPage'
import TeamPicker from '../components/TeamPicker'
import CoverageBanner from '../components/CoverageBanner'
import SourceDialog from '../components/SourceDialog'
import Edition from '../components/Edition'

export default function SharedNewspaperLayout({presentation}) {
  const {user,api} = useAuth()
  const [params, setParams] = useSearchParams()
  const scrum = presentation.role==='scrum_master'
  const agile = presentation.role==='agile_team'
  const team = scrum ? params.get('team') || user.default_team : user.team
  const date = params.get('as_of')
  const request = new URLSearchParams()
  if (date) request.set('as_of',date)
  if (scrum) request.set('team',team)
  const query = '?' + request
  const [result,setResult] = useState(null)
  const [error,setError] = useState('')
  const [source,setSource] = useState(null)
  useEffect(()=>{
    const controller = new AbortController()
    const options = {signal:controller.signal}
    setError('')
    setSource(null)
    Promise.all([api('/newspaper/me'+query,options), scrum ? api('/teams'+(date?'?as_of='+encodeURIComponent(date):''),options) : []])
      .then(([paper,teams])=>{
        const rank = {full:0,partial:1,none:2}
        teams.sort((a,b)=>rank[a.coverage.status]-rank[b.coverage.status]||a.team_name.localeCompare(b.team_name))
        if (!controller.signal.aborted) setResult({paper,teams,query})
      }).catch(e=>{if(!controller.signal.aborted) setError(e.message)})
    return ()=>controller.abort()
  },[api,query,scrum,date])
  const paper = result?.query===query ? result.paper : null
  const show = (metric,initial=0)=>setSource({metric,initial})
  return <main>
    <div className="tools">
      {scrum && <TeamPicker teams={result?.teams||[]} value={team} choose={key=>setParams({...date&&{as_of:date},team:key})}/>}
      {agile && <strong><LockKeyhole size={15}/>{user.team}</strong>}
      <label>As of <input aria-label="As of" type="date" value={date||paper?.as_of||''} onChange={e=>setParams({...scrum&&{team},...e.target.value&&{as_of:e.target.value}})}/></label>
      {paper?.insights?.length>0 && <button className="deskLink" onClick={()=>document.getElementById('analysis')?.scrollIntoView()}>Role analysis ↓</button>}
      {paper && <ReaderTools key={query} paper={paper} query={query} show={show} presentation={presentation}/>}
    </div>
    {error && <p role="alert">{error} <Link to={home(user)} reloadDocument>Reset edition</Link></p>}
    {!paper && !error && <p className="loading">Preparing your edition…</p>}
    {paper && <>
      <FrontPage paper={paper} show={show} presentation={presentation}/>
      <div className="columns">{paper.editions.map(e=><Edition key={e.edition} edition={e} query={query} show={show}/>)}</div>
      <RoleDesk key={query} paper={paper} show={show}/>
      <Sprint edition={paper.editions[1]} show={show}/>
      <Comparison teams={paper.comparison} show={show}/>
      <CoverageBanner coverage={paper.coverage}/>
      <div className="hint"><BookOpen size={15}/> Select a headline or number to inspect its source records.</div>
      {source && <SourceDialog paper={paper} {...source} query={query} close={()=>setSource(null)}/>}
    </>}
  </main>
}
