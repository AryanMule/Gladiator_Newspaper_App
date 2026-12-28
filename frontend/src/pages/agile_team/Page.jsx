import React from 'react'
import SharedNewspaperLayout from '../SharedNewspaperLayout'

const presentation = {
  role: 'agile_team',
  headline: 'Team report',
  guideTitle: 'Team report',
  guideDescription: 'See your assigned team’s open work, completed items, pull requests and Copilot activity. Engineering and AI figures require a team mapping.',
}

export default function Page() {
  return <SharedNewspaperLayout presentation={presentation}/>
}
