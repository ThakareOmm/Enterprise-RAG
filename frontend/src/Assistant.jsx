import React, { useEffect, useRef, useState } from 'react'
import { ArrowRight, ArrowUp, BookOpen, Clock3, Database, FileText, History, ShieldCheck, Sparkles, X } from 'lucide-react'
import { ErrorNote } from './shared'

const leavePrompt = ['Check workplace guidance', 'How many days of annual leave do employees receive?', BookOpen]
const rolePrompts = {
  Developer: [
    ['Look up a runbook', 'When can developers deploy to production?', FileText],
    ['Check backup retention', 'How long are PostgreSQL database backups retained?', Database],
    ['Check the on-call rotation', 'When does the engineering on-call rotation change?', Clock3],
  ],
  HR: [
    ['Find an HR policy', 'What is the salary structure for employees?', ShieldCheck],
    ['Check onboarding', 'When does HR send the new employee onboarding checklist?', FileText],
    leavePrompt,
  ],
  Employee: [
    leavePrompt,
    ['Find IT support', 'How do I contact the IT service desk?', FileText],
    ['Check reimbursement', 'What does travel reimbursement require?', BookOpen],
  ],
}

export function Assistant({ api, onSource, roles }) {
  const promptRole = ['Developer', 'HR'].find(role => roles.includes(role)) ?? 'Employee'
  const prompts = rolePrompts[promptRole]
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState([])
  const [history, setHistory] = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [historyError, setHistoryError] = useState('')
  const [saveHistory, setSaveHistory] = useState(true)
  const [confirmClear, setConfirmClear] = useState(false)
  const [clearing, setClearing] = useState(false)
  const input = useRef(null)
  const end = useRef(null)

  useEffect(() => {
    if (turns.length || loading) end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [turns, loading])

  async function ask(event) {
    event.preventDefault()
    const submitted = question.trim()
    if (!submitted || loading || clearing) return
    setError('')
    setLoading(true)
    try {
      const reply = await api('/chat', { method: 'POST', body: { question: submitted, save_history: saveHistory } })
      setTurns(items => [...items, reply])
      setQuestion('')
      setShowHistory(false)
      onSource(null)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setLoading(false)
    }
  }

  async function toggleHistory() {
    if (showHistory) return setShowHistory(false)
    setHistory([])
    setHistoryError('')
    setConfirmClear(false)
    setShowHistory(true)
    try { setHistory(await api('/chat/history')) } catch (failure) { setHistoryError(failure.message) }
  }

  async function clearHistory() {
    setClearing(true)
    try {
      await api('/chat/history', { method: 'DELETE' })
      setHistory([])
      setTurns(items => items.filter(item => item.id === null))
      setConfirmClear(false)
      setHistoryError('')
      onSource(null)
    } catch (failure) {
      setHistoryError(failure.message)
    } finally {
      setClearing(false)
    }
  }

  return <section className="assistant">
    <div className="assistant-tools">
      <button className="subtle" onClick={toggleHistory} aria-expanded={showHistory}><History size={16} /> History</button>
      {turns.length > 0 && <button className="subtle" disabled={loading} onClick={() => { setTurns([]); setQuestion(''); setError(''); onSource(null) }}>New chat</button>}
    </div>
    {showHistory && <section className="history-card" aria-label="Conversation history">
      <h2>Recent questions</h2>
      <ErrorNote message={historyError} />
      {!history.length && !historyError && <p className="muted">No recent questions to show.</p>}
      {history.map(item => <button key={item.id} onClick={() => { setTurns([item]); setShowHistory(false); onSource(null) }}>
        {item.question}<ArrowRight size={15} />
      </button>)}
      {history.length > 0 && (confirmClear
        ? <div className="actions history-actions">
          <button className="danger" disabled={clearing || loading} onClick={clearHistory}>Delete saved history</button>
          <button disabled={clearing} onClick={() => setConfirmClear(false)}>Cancel</button>
        </div>
        : <button disabled={loading} onClick={() => setConfirmClear(true)}>Clear history</button>)}
    </section>}
    {!turns.length && <div className="assistant-hero">
      <span className="hero-logo"><Sparkles size={24} /></span>
      <h1>What can I help you find?</h1>
      <p>Ask a question about your workspace documents.<br />Answers include citations you can open and verify.</p>
      <div className="prompt-grid">
        {prompts.map(([label, text, Icon]) => <button key={label} className="prompt" onClick={() => { setQuestion(text); input.current?.focus() }}>
          <Icon size={19} /><strong>{label}</strong><span>{text}</span><ArrowRight size={15} className="prompt-arrow" />
        </button>)}
      </div>
    </div>}
    <div className="turns" aria-live="polite">
      {turns.map((turn, index) => <div className="turn" key={turn.id ?? `unsaved-${index}`}>
        <div className="question-text">{turn.question}</div>
        <div className="reply"><span className="reply-icon"><Sparkles size={17} /></span><div className="reply-content">
          <h2>Grove {turn.id === null && <small>· Unsaved</small>}</h2><div className="answer">{turn.answer}</div>
          {!!turn.citations.length && <div className="citations" aria-label="Sources">{turn.citations.map((source, index) =>
            <button key={index} onClick={() => onSource(source)}><strong>{index + 1}</strong><FileText size={15} />{source.title}{source.page && ` · p. ${source.page}`}</button>
          )}</div>}
        </div></div>
      </div>)}
      {loading && <p className="working" role="status"><Sparkles size={17} /> Searching your documents…</p>}
      <div ref={end} />
    </div>
    <div className="composer">
      <ErrorNote message={error} />
      <form onSubmit={ask}>
        <label className="sr-only" htmlFor="question">Ask a question</label>
        <textarea id="question" ref={input} value={question} rows={2} maxLength={2000} onChange={event => setQuestion(event.target.value)}
          placeholder="Ask a question about your documents…"
          onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form.requestSubmit() } }} />
        <button className="primary icon-button" aria-label="Send question" disabled={loading || clearing || !question.trim()}><ArrowUp size={20} /></button>
      </form>
      <div className="composer-options">
        <label className="check"><input type="checkbox" checked={saveHistory} onChange={event => setSaveHistory(event.target.checked)} /> Save to history</label>
        <span><ShieldCheck size={14} /> Searches documents your account can access.</span>
      </div>
    </div>
  </section>
}

export function SourceReader({ api, source, onClose }) {
  const [state, setState] = useState({ source: null, result: null, error: '' })
  const dialog = useRef(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  useEffect(() => {
    let active = true
    api(`/documents/${source.document_id}/chunks/${source.chunk_id}`).then(result => {
      if (active) setState({ source, result, error: '' })
    }).catch(error => {
      if (active) setState({ source, result: null, error: error.message })
    })
    return () => { active = false }
  }, [api, source])
  const current = state.source === source
  return <dialog ref={dialog} className="source-reader" onCancel={onClose} aria-labelledby="source-heading">
    <header><div><p>Source passage</p><h2 id="source-heading">{current ? state.result?.title || 'Document' : 'Document'}</h2></div>
      <button autoFocus className="icon-button" aria-label="Close source" onClick={onClose}><X size={19} /></button></header>
    {!current && <p role="status">Checking source access…</p>}
    {current && <ErrorNote message={state.error} />}
    {current && state.result && <><p className="muted">{state.result.page ? `Page ${state.result.page}` : 'Indexed text'} </p>
      <blockquote>{source.quote}</blockquote><p className="passage">{state.result.content}</p></>}
  </dialog>
}
