import React, { useEffect, useRef, useState } from 'react'
import { Download, X } from 'lucide-react'
import { ErrorNote } from './shared'

export function MatchScore({ match }) {
  if (typeof match.score !== 'number') return null
  const label = match.score_kind === 'keyword' ? 'Keyword relevance' : 'Similarity'
  return <span className="match-score">{label} {match.score.toFixed(3)}</span>
}

export function DocumentPreview({ api, source, onClose }) {
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const dialog = useRef(null)
  const path = `/documents/${source.document_id}`

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams()
    if (source.version) params.set('version', source.version)
    if (source.chunk_id) params.set('chunk_id', source.chunk_id)
    api(`${path}/preview?${params}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setPreview(value) })
      .catch(failure => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [api, path, source])

  async function download() {
    if (!preview || downloading) return
    setDownloading(true)
    setError('')
    try {
      const file = await api(`${path}/download?version=${preview.version}`, { responseType: 'blob' })
      const url = URL.createObjectURL(file)
      const link = document.createElement('a')
      link.href = url
      link.download = preview.filename
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setDownloading(false)
    }
  }

  return <dialog ref={dialog} className="source-reader" onCancel={onClose} aria-labelledby="source-heading">
    <header>
      <div><p>Document preview</p><h2 id="source-heading">{preview?.title || 'Document'}</h2></div>
      <button autoFocus className="icon-button" aria-label="Close source" onClick={onClose}><X size={19} /></button>
    </header>
    {!preview && !error && <p role="status">Checking document access…</p>}
    <ErrorNote message={error} />
    {preview && <>
      <MatchScore match={source} />
      <section className="document-overview" aria-label="Document summary">
        <h3>Summary</h3>
        <ul>{preview.summary.map(line => <li key={line}>{line}</li>)}</ul>
      </section>
      <div className="document-download">
        <button className="primary" onClick={download} disabled={downloading}>
          <Download size={16} />{downloading ? 'Downloading…' : preview.has_original ? 'Download document' : 'Download indexed text'}
        </button>
        {!preview.has_original && <p className="muted">This older document is available as a text export.</p>}
      </div>
      {preview.passage && <section className="document-overview" aria-label="Cited passage">
        <h3>{preview.passage.page ? `Cited passage · Page ${preview.passage.page}` : 'Cited passage'}</h3>
        <blockquote>{source.quote}</blockquote><p className="passage">{preview.passage.content}</p>
      </section>}
    </>}
  </dialog>
}
