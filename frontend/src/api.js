// Tiny fetch wrapper: adds the login token, parses JSON, turns server errors into readable messages.
const TOKEN_KEY = 'apple_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

function message(detail) {
  if (!detail) return 'Something went wrong'
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ')
  return JSON.stringify(detail)
}

async function request(method, path, body) {
  let res
  try {
    res = await fetch('/api' + path, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(getToken() ? { Authorization: 'Bearer ' + getToken() } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the server. Check the computer is on and Wi-Fi is connected.')
  }
  if (res.status === 401 && path !== '/login') {
    setToken(null)
    window.dispatchEvent(new Event('apple-logout'))
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new Error(message(data?.detail))
  return data
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b ?? {}),
  put: (p, b) => request('PUT', p, b),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  // download a file (backup) with the auth header
  async download(path, filename) {
    const res = await fetch('/api' + path, { headers: { Authorization: 'Bearer ' + getToken() } })
    if (!res.ok) throw new Error('Download failed')
    const url = URL.createObjectURL(await res.blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: filename })
    a.click()
    URL.revokeObjectURL(url)
  },
}
