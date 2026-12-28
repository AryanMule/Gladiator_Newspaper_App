import React from 'react'
import {createRoot} from 'react-dom/client'
import {BrowserRouter, Routes, Route, Navigate, Link} from 'react-router-dom'
import '@fontsource/unifrakturmaguntia/latin-400.css'
import '@fontsource-variable/dm-sans/index.css'
import '@fontsource-variable/source-serif-4/index.css'
import {AuthProvider, ProtectedRoute, home, useAuth} from './auth'
import CxoPage from './pages/cxo/Page'
import ProductManagerPage from './pages/product_manager/Page'
import DevopsPage from './pages/devops/Page'
import ScrumMasterPage from './pages/scrum_master/Page'
import AgileTeamPage from './pages/agile_team/Page'
import LoginPage from './pages/LoginPage'
import Header from './components/Header'
import './style.css'

const rolePages = {cxo: CxoPage,product_manager: ProductManagerPage,devops: DevopsPage,scrum_master: ScrumMasterPage,agile_team: AgileTeamPage}

function App() {
  const {user} = useAuth()
  return <div className={'page ' + (user?'reader':'visitor')}>
    <Header/>
    <Routes>
      <Route path="/login" element={<LoginPage/>}/>
      {Object.entries(rolePages).map(([role, Page]) => <Route key={role} path={home({role})} element={
        <ProtectedRoute allowedRoles={[role]}><Page/></ProtectedRoute>
      }/>)}
      <Route path="/403" element={user ? <main className="loading"><h1>Access restricted</h1>
        <p>This edition is outside your assigned access.</p><Link to={home(user)}>Return to my newspaper</Link></main> : <Navigate to="/login" replace/>}/>
      <Route path="*" element={<Navigate replace to={home(user)}/>}/>
    </Routes>
    <footer><span>Prodify Newspaper</span><span>✦</span><span>For internal use only</span></footer>
  </div>
}

createRoot(document.getElementById('root')).render(<BrowserRouter><AuthProvider><App/></AuthProvider></BrowserRouter>)
