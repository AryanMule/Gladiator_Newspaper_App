import React from 'react'
import {Info} from 'lucide-react'

const groups = {ado_sprint:'Sprint items', burndown:'Burndown', capacity:'Capacity', pull_requests:'Pull requests', commits:'Commits', copilot:'Copilot'}

export default function CoverageBanner({coverage}) {
  if (!coverage) return null
  const missing = Object.keys(groups).filter(k=>coverage.sources[k]==='none')
  const partial = Object.keys(groups).filter(k=>coverage.sources[k]==='partial')
  if (!missing.length && !partial.length) return null
  return <aside><Info size={16}/><span><b>Coverage note</b> · This week
    {!!missing.length && ' · Unavailable — '+missing.map(k=>groups[k]).join(', ')}
    {!!partial.length && ' · Incomplete — '+partial.map(k=>groups[k]).join(', ')}
  </span></aside>
}

