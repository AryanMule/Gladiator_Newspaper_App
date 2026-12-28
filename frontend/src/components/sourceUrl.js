export default function sourceUrl(source,index,query) {
  const params = new URLSearchParams(query)
  params.set('edition',source.edition)
  params.set('sheet',source.sheets[index])
  return '/sources/'+source.view+'/'+source.ids[index]+'?'+params
}

