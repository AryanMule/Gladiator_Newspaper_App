import React, {useState} from 'react'
import {Link} from 'react-router-dom'
import {LogOut, Newspaper as NewsIcon} from 'lucide-react'
import {roles, home, useAuth} from '../auth'

export default function Header() {
  const {user, logout} = useAuth()
  const [error,setError] = useState(false)
  return <header>
    {user && <div className="account">
      <span className="label"><NewsIcon size={16}/> Weekly edition</span>
      <strong>{roles[user.role]}</strong><span>{user.display_name || user.username}</span>
      <button onClick={() => logout().catch(() => setError(true))}><LogOut size={15}/>Log out</button>
      {error && <span role="alert">Logout failed. Please retry.</span>}
    </div>}
    <Link to={home(user)} className="masthead">Prodify Newspaper</Link>
    {!user && <div className="strip label"><span>Team intelligence</span><span>✦ &nbsp; Weekly edition &nbsp; ✦</span><span>Internal circulation</span></div>}
  </header>
}

