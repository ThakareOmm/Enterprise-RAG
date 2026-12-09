export function makeApi(onExpired) {
  return async function api(path, options = {}) {
    const headers = new Headers(options.headers)
    headers.set('X-Grove-Browser', '1')
    const settings = { ...options, headers, credentials: 'same-origin' }
    if (options.body && !(options.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json')
      settings.body = JSON.stringify(options.body)
    }
    const response = await fetch('/api' + path, settings)
    if (response.status === 204) return
    const data = await response.json().catch(() => ({}))
    if (response.status === 401 && path !== '/auth/login') onExpired()
    if (!response.ok) {
      const detail = data.detail || (response.status === 429 ? 'Too many requests. Try again shortly.' : 'The request failed. Try again.')
      const requestId = response.headers.get('X-Request-ID')
      const message = response.status >= 500 && requestId ? `${detail} Reference ${requestId}.` : detail
      throw Object.assign(new Error(message), { status: response.status })
    }
    return data
  }
}
