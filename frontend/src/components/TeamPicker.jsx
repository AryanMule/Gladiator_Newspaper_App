import React, {useEffect, useRef, useState} from 'react'
import {ChevronDown, Search} from 'lucide-react'

const coverageNames = {full:'Full', partial:'Partial', none:'No data'}

export default function TeamPicker({teams, value, choose}) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const picker = useRef(null)
  useEffect(() => {
    function close(e) {
      if (!picker.current?.contains(e.target) || e.key==='Escape') setOpen(false)
    }
    document.addEventListener('pointerdown',close)
    document.addEventListener('keydown',close)
    return () => {
      document.removeEventListener('pointerdown',close)
      document.removeEventListener('keydown',close)
    }
  },[])
  const options = teams.filter(t=> t.team_name.toLowerCase().includes(search.trim().toLowerCase()))
  return <div className="picker" ref={picker}>
    <button className="team" aria-expanded={open} onClick={()=>{setSearch('');setOpen(!open)}}>
      {teams.find(t=>t.team_key===value)?.team_name || value}<ChevronDown size={16}/>
    </button>
    {open && <div className="menu">
      <div className="field"><Search/><input autoFocus type="search" aria-label="Search teams" placeholder="Search teams" value={search} onChange={e=>setSearch(e.target.value)}/></div>
      <div className="choices">{options.map(t=><button key={t.team_key} aria-pressed={value===t.team_key} onClick={()=>{choose(t.team_key);setOpen(false)}}>
        {t.team_name}<small className={t.coverage.status}>{coverageNames[t.coverage.status]}</small>
      </button>)}{!options.length && <p>No matching teams.</p>}</div>
    </div>}
  </div>
}

