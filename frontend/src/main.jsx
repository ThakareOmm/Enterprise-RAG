import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowRight, BookOpen, Clock3, Database, LogOut, MessageSquare,
  Settings2, ShieldCheck, UserRound,
} from 'lucide-react'
import { makeApi } from './api'
import { Assistant } from './Assistant'
import { DocumentPreview } from './DocumentPreview'
import { Library, Administration, Activity, Account } from './WorkspacePages'
import { Brand, ErrorNote } from './shared'
import './styles.css'

const sections = [
  ['assistant', 'Assistant', MessageSquare],
  ['library', 'Document library', BookOpen],
  ['admin', 'Administration', Settings2, true],
  ['activity', 'Audit activity', Clock3, true],
  ['account', 'My account', UserRound],
]

function SignIn({ api, onLogin, notice }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function signIn(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api('/auth/login', { method: 'POST', body: values })
      onLogin()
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
      {notice && <p className="feedback success" role="status">{notice}</p>}
      <label>Email<input name="email" type="email" placeholder="you@company.com" autoComplete="username" required maxLength={254} /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={256} /></label>
      <ErrorNote message={error} />
      <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <ArrowRight size={17} /></button>
    </form></section>
  </main>
}

function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(true)
  const [page, setPage] = useState('assistant')
  const [source, setSource] = useState(null)
  const [notice, setNotice] = useState('')
  const [loadError, setLoadError] = useState('')
  const [sessionCheck, setSessionCheck] = useState(0)

  const clearUser = useCallback(() => {
    setUser(null)
    setSource(null)
    setPage('assistant')
    setLoadError('')
  }, [])
  const api = useMemo(() => makeApi(clearUser), [clearUser])

  useEffect(() => {
    let active = true
    api('/auth/me').then(account => active && setUser(account))
      .catch(error => active && error.status !== 401 && setLoadError(error.message))
      .finally(() => active && setChecking(false))
    return () => { active = false }
  }, [api, sessionCheck])

  useEffect(() => {
    const query = new URLSearchParams(window.location.search)
    if (!query.has('drive')) return
    setNotice(query.get('drive') === 'connected' ? 'Google Drive connected.' : 'Drive connection failed. Use the Google account matching your workspace email.')
    setPage('library')
    window.history.replaceState({}, '', window.location.pathname)
  }, [])

  function checkSession() {
    setChecking(true)
    setLoadError('')
    setSessionCheck(value => value + 1)
  }

  async function signOut() {
    setLoadError('')
    try {
      await api('/auth/logout', { method: 'POST' })
      clearUser()
    } catch (error) {
      if (error.status !== 401) setLoadError(error.message)
    }
  }

  if (checking || (!user && loadError)) return <main className="loading-screen">
    <Brand /><p role="status">{loadError || 'Opening your workspace…'}</p>
    {loadError && <div className="actions"><button onClick={checkSession}>Retry</button></div>}
  </main>
  if (!user) return <SignIn api={api} onLogin={() => { setNotice(''); checkSession() }} notice={notice} />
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
      <ErrorNote message={loadError} />
      {currentPage === 'assistant' && <Assistant api={api} onSource={setSource} roles={user.roles} />}
      {currentPage === 'library' && <Library api={api} admin={admin} onPreview={setSource} />}
      {currentPage === 'admin' && <Administration api={api} />}
      {currentPage === 'activity' && <Activity api={api} />}
      {currentPage === 'account' && <Account api={api} user={user} onPasswordChanged={() => {
        clearUser()
        setNotice('Password updated. Sign in again with your new password.')
      }} />}
    </main>
    {source && <DocumentPreview key={`${source.document_id}-${source.chunk_id ?? 'preview'}`} api={api}
      source={source} onClose={() => setSource(null)} />}
  </div>
}

createRoot(document.getElementById('root')).render(<App />)
