import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Cloud, FileText, FolderOpen, RefreshCw, Search, Upload, UserPlus } from 'lucide-react'
import { ErrorNote } from './shared'

const roles = ['Admin', 'Developer', 'Employee', 'HR']
const date = value => new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))

function PageHeading({ title, children }) {
  return <header className="page-heading"><h1>{title}</h1>{children && <p>{children}</p>}</header>
}

function useData(api, path) {
  const [result, setResult] = useState({})
  const request = useRef(null)
  const reload = useCallback(async () => {
    request.current?.abort()
    const next = new AbortController()
    request.current = next
    try {
      const data = await api(path, { signal: next.signal })
      if (!next.signal.aborted) setResult({ path, data })
    } catch (failure) {
      if (!next.signal.aborted) setResult({ path, error: failure.message })
    }
  }, [api, path])
  useEffect(() => {
    reload()
    return () => request.current?.abort()
  }, [reload])
  return { ...(result.path === path ? result : {}), reload }
}

function ActionForm({ children, run, onSuccess, className, reset = true }) {
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const result = await run(new FormData(form))
      if (reset) form.reset()
      setMessage(result || 'Saved.')
      await onSuccess?.()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return <form onSubmit={submit} className={className}>
    <fieldset disabled={busy}>{children}</fieldset>
    {busy && <p className="feedback" role="status">Working…</p>}
    {message && <p className="feedback success" role="status">{message}</p>}
    <ErrorNote message={error} />
  </form>
}

function DriveConnection({ api, admin, refresh }) {
  const { data, error, reload } = useData(api, '/drive/status')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  if (!data?.enabled) return <ErrorNote message={error} />

  async function connect() {
    setBusy(true)
    setActionError('')
    try {
      const next = await api('/drive/connect', { method: 'POST' })
      window.location.assign(next.url)
    } catch (failure) {
      setActionError(failure.message)
      setBusy(false)
    }
  }

  async function disconnect() {
    setBusy(true)
    setActionError('')
    try {
      await api('/drive/connection', { method: 'DELETE' })
      await Promise.all([reload(), refresh()])
    } catch (failure) {
      setActionError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel">
    <div className="panel-heading"><Cloud size={21} /><div><h2>Google Drive</h2><p>{data.email || 'Connect the Google account that matches your workspace email.'}</p></div></div>
    <button disabled={busy} onClick={data.email ? disconnect : connect}>{data.email ? 'Disconnect' : 'Connect Google Drive'}</button>
    <ErrorNote message={actionError} />
    {admin && data.email && <ActionForm className="drive-form" onSuccess={refresh} run={async values => {
      const result = await api('/drive/sync', { method: 'POST', body: { file_id: values.get('file_id').trim() } })
      return result.updated ? `Indexed ${result.title}.` : `${result.title} is up to date.`
    }}>
      <label>Drive file ID<input name="file_id" placeholder="ID from the file’s share link" required maxLength={150} /></label>
      <button className="primary"><RefreshCw size={16} /> Sync file</button>
    </ActionForm>}
  </section>
}

export function Library({ api, admin, onPreview }) {
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const pageSize = 15
  const params = new URLSearchParams({ q: query, limit: pageSize + 1, offset: page * pageSize })
  const { data, error, reload } = useData(api, '/documents?' + params)
  const visible = data?.slice(0, pageSize)
  return <section className="workspace-page">
    <PageHeading title="Document library">Browse the sources available to your account.</PageHeading>
    <div className="panel-grid">
      {admin && <section className="panel">
        <div className="panel-heading"><Upload size={21} /><div><h2>Upload a document</h2><p>PDF or UTF-8 TXT, up to 10 MB. Set sharing in Administration.</p></div></div>
        <ActionForm onSuccess={reload} run={async values => {
          const result = await api('/documents/upload', { method: 'POST', body: values })
          return `Indexed ${result.title} into ${result.chunk_count} passage${result.chunk_count === 1 ? '' : 's'}.`
        }}>
          <label>File<input type="file" name="file" accept=".pdf,.txt" required /></label>
          <button className="primary">Upload and index</button>
        </ActionForm>
      </section>}
      <DriveConnection api={api} admin={admin} refresh={reload} />
    </div>
    <section className="panel">
      <div className="panel-heading between"><div><h2>Available documents</h2><p>{!data && !error && 'Loading sources…'}</p></div>
        <button className="icon-button" onClick={reload} aria-label="Refresh documents" title="Refresh documents"><RefreshCw size={18} /></button>
      </div>
      <form className="document-search" onSubmit={event => {
        event.preventDefault()
        setPage(0)
        setQuery(new FormData(event.currentTarget).get('q').trim())
      }}>
        <label>Search by title<input name="q" type="search" placeholder="Document title" maxLength={100} /></label>
        <button><Search size={16} /> Search</button>
        {query && <button type="reset" onClick={() => { setQuery(''); setPage(0) }}>Clear</button>}
      </form>
      <ErrorNote message={error} />
      {visible?.length === 0 && <div className="empty"><FolderOpen size={24} /> No available documents match this page.</div>}
      {!!visible?.length && <ul className="documents">{visible.map(doc => <li key={doc.id}>
        <span className="file-icon"><FileText size={18} /></span><div><strong>{doc.title}</strong><small>Version {doc.version} · {date(doc.updated_at)}</small></div>
        <span className="label">{doc.source === 'drive' ? 'Google Drive' : doc.source === 'demo' ? 'Sample' : 'Upload'}</span>
        <button className="subtle" onClick={() => onPreview({ document_id: doc.id, version: doc.version })}>
          Preview <span className="sr-only">{doc.title}</span>
        </button>
      </li>)}</ul>}
      {(page > 0 || data?.length > pageSize) && <nav className="actions pagination" aria-label="Document pages">
        <button disabled={!page} onClick={() => setPage(value => value - 1)}>Previous</button>
        <span>Page {page + 1}</span>
        <button disabled={!data || data.length <= pageSize || (page + 1) * pageSize > 100000}
          onClick={() => setPage(value => value + 1)}>Next</button>
      </nav>}
    </section>
  </section>
}

function RoleChoices({ selected = [] }) {
  return <div className="checkboxes" role="group" aria-label="Roles">{roles.map(role => <label key={role}>
    <input type="checkbox" name="roles" value={role} defaultChecked={selected.includes(role)} />{role}
  </label>)}</div>
}

function userBody(values) {
  const selected = values.getAll('roles')
  if (!selected.length) throw new Error('Choose at least one role.')
  return { roles: selected, active: values.has('active') }
}

export function Administration({ api }) {
  const accounts = useData(api, '/admin/users')
  const docs = useData(api, '/admin/documents')
  const [tab, setTab] = useState('permissions')

  return <section className="workspace-page">
    <PageHeading title="Administration">Manage document access and workspace accounts.</PageHeading>
    <nav className="tabs" aria-label="Administration">
      <button aria-pressed={tab === 'permissions'} onClick={() => setTab('permissions')}>Document permissions</button>
      <button aria-pressed={tab === 'users'} onClick={() => setTab('users')}>User accounts</button>
    </nav>
    {tab === 'permissions' ? <>
      <ErrorNote message={docs.error} />
      <section className="panel">
        <h2>Document access</h2><p className="muted">An explicit deny overrides a role grant or ownership.</p>
        {!docs.data && !docs.error && <p>Loading documents…</p>}
        {docs.data?.length === 0 && <p>No uploaded or sample documents to manage.</p>}
        <div className="management-list">{docs.data?.map(doc => <details key={doc.id}>
          <summary>{doc.title || `Restricted document · ${doc.id}`}</summary>
          <div className="policy-row">{roles.map(role => <PolicyControl key={role} api={api} doc={doc} role={role} refresh={docs.reload} />)}</div>
          <div className="owner-control"><ActionForm reset={false} onSuccess={docs.reload} run={async values => {
            await api(`/admin/documents/${doc.id}/owner`, { method: 'PATCH', body: { owner_id: Number(values.get('owner_id')) } })
          }}>
            <label>Document owner<select name="owner_id" key={`${doc.owner_id}-${!!accounts.data}`} defaultValue={doc.owner_id}>
              {accounts.data?.map(user => <option key={user.id} value={user.id}>{user.email}</option>)}
            </select></label><button disabled={!accounts.data}>Transfer ownership</button>
          </ActionForm></div>
          {doc.source === 'upload' && <div className="document-actions">
            <ActionForm onSuccess={docs.reload} run={async values => {
              values.set('version', String(doc.version))
              const updated = await api(`/documents/${doc.id}/file`, { method: 'PUT', body: values })
              return `Indexed version ${updated.version}. Existing access rules still apply.`
            }}>
              <label>Replace with a new PDF or TXT file<input name="file" type="file" accept=".pdf,.txt" required /></label>
              <button>Replace file</button>
            </ActionForm>
            <ActionForm onSuccess={docs.reload} run={async () => {
              await api(`/documents/${doc.id}?version=${doc.version}`, { method: 'DELETE' })
            }}>
              <label className="check"><input type="checkbox" required /> Permanently remove this document and answers based on it.</label>
              <button className="danger">Remove document</button>
            </ActionForm>
          </div>}
        </details>)}</div>
      </section>
    </> : <>
      <ErrorNote message={accounts.error} />
      <div className="panel-grid">
        <section className="panel">
          <div className="panel-heading"><UserPlus size={21} /><div><h2>Create an account</h2><p>Assign at least one workspace role.</p></div></div>
          <ActionForm onSuccess={accounts.reload} run={async values => {
            await api('/admin/users', { method: 'POST', body: {
              ...userBody(values), email: values.get('email'), password: values.get('password'),
            } })
            return 'Account created.'
          }}>
            <label>Email<input name="email" type="email" required maxLength={254} /></label>
            <label>Initial password<input name="password" type="password" required minLength={12} maxLength={256} autoComplete="new-password" /></label>
            <RoleChoices selected={['Employee']} />
            <label className="check"><input type="checkbox" name="active" defaultChecked /> Active</label>
            <button className="primary">Create account</button>
          </ActionForm>
        </section>
        <section className="panel"><h2>Workspace accounts</h2>
          <div className="management-list">{accounts.data?.map(user => <details key={user.id}>
            <summary>{user.email} <small>{user.active ? user.roles.join(', ') : 'Inactive'}</small></summary>
            <ActionForm key={JSON.stringify(user)} reset={false} onSuccess={accounts.reload} run={async values => {
              await api(`/admin/users/${user.id}`, { method: 'PATCH', body: userBody(values) })
            }}>
              <RoleChoices selected={user.roles} />
              <label className="check"><input type="checkbox" name="active" defaultChecked={user.active} /> Active</label>
              <button>Save account</button>
            </ActionForm>
          </details>)}</div>
        </section>
      </div>
    </>}
  </section>
}

function PolicyControl({ api, doc, role, refresh }) {
  const value = String(doc.permissions[role] ?? 'unset')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function change(event) {
    const next = event.target.value
    setBusy(true)
    setError('')
    try {
      await api('/admin/permissions', { method: 'POST', body: { document_id: doc.id, role, can_read: next === 'unset' ? null : next === 'true' } })
      await refresh()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }
  return <div><label>{role}<select value={value} onChange={change} disabled={busy}>
    <option value="unset">No rule</option><option value="true">Allow</option><option value="false">Deny</option>
  </select></label><ErrorNote message={error} /></div>
}

export function Activity({ api }) {
  const { data, error, reload } = useData(api, '/admin/audit-logs')
  return <section className="workspace-page">
    <PageHeading title="Audit activity">Review recent access decisions and administrative changes.</PageHeading>
    <section className="panel">
      <div className="panel-heading between"><h2>Recent events</h2><button className="icon-button" aria-label="Refresh audit log" onClick={reload}><RefreshCw size={18} /></button></div>
      <ErrorNote message={error} />
      {data?.length === 0 && <p>No activity recorded.</p>}
      {!!data?.length && <div className="table-wrap"><table><thead><tr><th>Event</th><th>Actor</th><th>Time</th><th>Details</th></tr></thead>
        <tbody>{data.map(event => <tr key={event.id}><td>{event.event_type}</td><td>{event.user_id ?? '—'}</td>
          <td>{date(event.created_at)}</td><td><code>{Object.entries(event.detail).map(([key, value]) => `${key}=${value}`).join(' · ') || '—'}</code></td></tr>
        )}</tbody></table></div>}
    </section>
  </section>
}

export function Account({ api, user, onPasswordChanged }) {
  return <section className="workspace-page">
    <PageHeading title="My account">{user.email}</PageHeading>
    <section className="panel account-panel">
      <div className="panel-heading"><div><h2>Change password</h2><p>After changing your password, sign in again on each device.</p></div></div>
      <ActionForm onSuccess={onPasswordChanged} run={async values => {
        await api('/auth/password', { method: 'POST', body: Object.fromEntries(values) })
      }}>
        <label>Current password<input name="current_password" type="password" autoComplete="current-password" required maxLength={256} /></label>
        <label>New password<input name="new_password" type="password" autoComplete="new-password" required minLength={12} maxLength={256} /></label>
        <button className="primary">Change password</button>
      </ActionForm>
    </section>
  </section>
}
