import React, {useState} from 'react'
import {Navigate} from 'react-router-dom'
import {ArrowRight, Eye, EyeOff, LockKeyhole, UserRound} from 'lucide-react'
import {home, useAuth} from '../auth'
import City from '../components/City'

export default function LoginPage() {
  const {user, login} = useAuth()
  const [visible, setVisible] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(false)
  if (user) return <Navigate replace to={home(user)}/>
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setPending(true)
    setError(false)
    try { await login(form.get('username').trim(), form.get('password')) }
    catch { setError(true) }
    finally { setPending(false) }
  }
  return <main className="login">
    <section className="lead">
      <City/>
      <h1>Your week, in print.</h1>
      <p>Catch up on last week, see what needs attention today and look ahead to what’s next.</p>
    </section>
    <section className="signin">
      <form onSubmit={submit}>
        <div className="label red"><span className="dash"/>Reader sign-in</div>
        <h2>Welcome back</h2>
        <p>Sign in to read your team’s weekly edition.</p>
        <label htmlFor="username">Username</label>
        <div className="field"><UserRound/><input id="username" autoComplete="username" name="username" placeholder="Enter your username" required/></div>
        <label htmlFor="password">Password</label>
        <div className="field"><LockKeyhole/><input type={visible?'text':'password'} id="password" autoComplete="current-password" name="password" placeholder="Enter your password" required/>
          <button type="button" aria-label={visible?'Hide password':'Show password'} onClick={() => setVisible(!visible)}>{visible?<EyeOff/>:<Eye/>}</button>
        </div>
        {error && <p role="alert">Invalid username or password</p>}
        <button className="primary" disabled={pending}>{pending?'Signing in…':'Sign in'}<ArrowRight size={19}/></button>
      </form>
    </section>
  </main>
}

