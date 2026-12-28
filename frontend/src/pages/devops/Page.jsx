import React from "react"
import SharedNewspaperLayout from "../SharedNewspaperLayout"

const presentation = {
  role: "devops",
  headline: "Engineering report",
  guideTitle: "Engineering report",
  guideDescription: "Track requests opened and merged, review delays, repository commits and AI usage. A request can open and merge in different weeks. Commit counts cover entire sprints.",
}

export default function Page() {
  return <SharedNewspaperLayout presentation={presentation}/>
}
