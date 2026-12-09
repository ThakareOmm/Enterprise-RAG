import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowRight, BookOpen, Clock3, Database, LogOut, MessageSquare,
  Settings2, ShieldCheck,
} from 'lucide-react'
import { makeApi } from './api'
import { Assistant, SourceReader } from './Assistant'
import { Library, Administration, Activity } from './WorkspacePages'
import { Brand, ErrorNote } from './shared'
import './styles.css'

const TOKEN_KEY = 'grove-session'
const sections = [
  ['assistant', 'Assistant', MessageSquare],
  ['library', 'Document library', BookOpen],
  ['admin', 'Administration', Settings2, true],
  ['activity', 'Audit activity', Clock3, true],
]

function SignIn({ api, onLogin }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function signIn(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      const data = await api('/auth/login', { method: 'POST', body: values })
      onLogin(data.access_token)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return <main className="login-shell">
    <section className="login-brand">
      <Brand />
      <div><span className="logo-feature"><ShieldCheck size={33} /></span><h1>Company knowledge, securely shared.</h1>
        <p>Search internal documents and trace each answer back to a source you can access.</p></div>
      <span className="login-foot"><Database size={15} /> Enterprise knowledge workspace</span>
    </section>
    <section className="login-main"><form onSubmit={signIn} className="login-form">
      <h2>Sign in</h2><p>Use your workspace account to continue.</p>
      <label>Email<input name="email" type="email" placeholder="you@company.com" autoComplete="username" required maxLength={254} /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={256} /></label>
      <ErrorNote message={error} />
      <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <ArrowRight size={17} /></button>
    </form></section>
  </main>
}

function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY))
  const [user, setUser] = useState(null)
  const [page, setPage] = useState('assistant')
  const [source, setSource] = useState(null)
  const [notice, setNotice] = useState('')
  const [loadError, setLoadError] = useState('')
  const [sessionCheck, setSessionCheck] = useState(0)

  const signOut = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY)
    setToken(null)
    setUser(null)
    setSource(null)
    setPage('assistant')
    setLoadError('')
  }, [])
  const api = useMemo(() => makeApi(token, signOut), [token, signOut])

  useEffect(() => {
    if (!token) return
    let active = true
    api('/auth/me').then(account => active && setUser(account))
      .catch(error => active && setLoadError(error.message))
    return () => { active = false }
  }, [api, token, sessionCheck])

  useEffect(() => {
    const query = new URLSearchParams(window.location.search)
    if (!query.has('drive')) return
    setNotice(query.get('drive') === 'connected' ? 'Google Drive connected.' : 'Drive connection failed. Use the Google account matching your workspace email.')
    setPage('library')
    window.history.replaceState({}, '', window.location.pathname)
  }, [])

  function signIn(nextToken) {
    sessionStorage.setItem(TOKEN_KEY, nextToken)
    setToken(nextToken)
  }

  if (!token) return <SignIn api={api} onLogin={signIn} />
  if (!user) return <main className="loading-screen">
    <Brand /><p role="status">{loadError || 'Opening your workspace…'}</p>
    {loadError && <div className="actions"><button onClick={() => { setLoadError(''); setSessionCheck(value => value + 1) }}>Retry</button><button onClick={signOut}>Sign out</button></div>}
  </main>
  const admin = user.roles.includes('Admin')
  const currentPage = !admin && ['admin', 'activity'].includes(page) ? 'assistant' : page
  return <div className="workspace">
    <aside className="sidebar">
      <Brand />
      <nav aria-label="Workspace" className="navigation">
        {sections.filter(([, , , adminOnly]) => !adminOnly || admin).map(([key, label, Icon]) =>
          <button key={key} aria-current={currentPage === key ? 'page' : undefined}
            onClick={() => { setPage(key); setSource(null); setNotice('') }}><Icon size={18} />{label}</button>
        )}
      </nav>
      <div className="sidebar-foot">
        <div className="identity" title={`${user.email} · ${user.roles.join(', ')}`}><span className="avatar">{user.email[0].toUpperCase()}</span><div><strong>{user.email.split('@')[0]}</strong><small>{user.roles.join(' · ')}</small></div></div>
        <button className="icon-button signout" onClick={signOut} aria-label="Sign out" title="Sign out"><LogOut size={18} /></button>
      </div>
    </aside>
    <main id="main" className="main-pane">
      <header className="topbar">
        <div className="breadcrumb">Workspace <span>/</span> <strong>{sections.find(section => section[0] === currentPage)[1]}</strong></div>
        <div className="status"><ShieldCheck size={16} /> <span>Permission-aware access</span></div>
      </header>
      {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')}>Dismiss</button></div>}
      {currentPage === 'assistant' && <Assistant api={api} onSource={setSource} />}
      {currentPage === 'library' && <Library api={api} admin={admin} />}
      {currentPage === 'admin' && <Administration api={api} />}
      {currentPage === 'activity' && <Activity api={api} />}
    </main>
    {source && <SourceReader api={api} source={source} onClose={() => setSource(null)} />}
  </div>
}

createRoot(document.getElementById('root')).render(<App />)
