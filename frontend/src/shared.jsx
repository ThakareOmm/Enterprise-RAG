import React from 'react'
import { Layers3 } from 'lucide-react'

export function Brand() {
  return <div className="brand"><span className="brand-icon"><Layers3 size={23} /></span><div>Grove<small>Knowledge Assistant</small></div></div>
}

export function ErrorNote({ message }) {
  return message && <p className="feedback error" role="alert">{message}</p>
}
