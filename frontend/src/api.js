export function makeApi(token, onExpired) {
  return async function api(path, options = {}) {
    const headers = new Headers(options.headers)
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const settings = { ...options, headers }
    if (options.body && !(options.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json')
      settings.body = JSON.stringify(options.body)
    }
    const response = await fetch('/api' + path, settings)
    if (response.status === 204) return
    const data = await response.json().catch(() => ({}))
    if (response.status === 401 && token) onExpired()
    if (!response.ok) {
      throw new Error(data.detail || (response.status === 429 ? 'Too many requests. Try again shortly.' : 'The request failed. Try again.'))
    }
    return data
  }
}
