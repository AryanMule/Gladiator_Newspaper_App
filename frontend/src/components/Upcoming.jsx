import React, {useEffect, useState} from 'react'
import {BookOpen} from 'lucide-react'
import {useAuth} from '../auth'
import {fmt} from './FrontPage'
import sourceUrl from './sourceUrl'

export default function Upcoming({lead,query,show}) {
  const {api} = useAuth()
  const [stories,setStories] = useState([])
  useEffect(()=>{
    const controller = new AbortController()
    const {ids} = lead.source
    Promise.all(ids.slice(0,3).map((id,index)=>api(sourceUrl(lead.source,index,query),{signal:controller.signal})))
      .then(items=>{if (!controller.signal.aborted) setStories(items)})
      .catch(()=>setStories([]))
    return ()=>controller.abort()
  },[lead,api,query])
  return <>
    {stories.map((story,i)=><button className="story" key={story.source_row} onClick={()=>show(lead,i)}>
      <span className="label red">Target {fmt(story.target_date.slice(0,10))} · {story.issue_type}</span>
      <span>{story.title} <BookOpen size={14}/></span>
    </button>)}
    {lead.source.ids.length>stories.length && <button className="all" onClick={()=>show(lead)}>Browse all targets →</button>}
  </>
}

