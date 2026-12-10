export function makeApi(onExpired) {
  return async function api(path, options = {}) {
    const { responseType, ...request } = options
    const headers = new Headers(request.headers)
    headers.set('X-Grove-Browser', '1')
    const settings = { ...request, headers, credentials: 'same-origin' }
    if (request.body && !(request.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json')
      settings.body = JSON.stringify(request.body)
    }
    const response = await fetch('/api' + path, settings)
    if (response.status === 204) return
    if (response.ok && responseType === 'blob') return response.blob()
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
