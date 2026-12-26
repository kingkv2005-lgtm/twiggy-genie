// Adapt the real server response at one boundary so the UI stays simple.
const BASE = (import.meta.env.VITE_API_BASE_URL ?? import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
export const token = {
  get: () => sessionStorage.getItem('tg_token'),
  set: t => sessionStorage.setItem('tg_token', t),
  clear: () => sessionStorage.removeItem('tg_token'),
}
const cartFrom = c => ({
  ...c,
  restaurant: c.items?.[0]?.restaurant_name ?? '',
  items: (c.items ?? []).map(i => ({ ...i, item_id: i.id, qty: i.quantity, unit_price: i.price })),
  subtotal: c.total, fees: 0,
})
const previewFrom = p => ({
  ...p,
  ...cartFrom(p.cart),
  needs_extra_confirmation: p.requires_high_value_confirmation || p.requires_budget_override,
  warnings: [
    ...(p.requires_budget_override ? ['This exceeds your usual budget. A second confirmation is required.'] : []),
    ...(p.requires_high_value_confirmation ? ['Orders above ₹2,000 require a second confirmation.'] : []),
  ],
})
const orderFrom = o => ({
  ...cartFrom(o.cart), ...o,
  created_at: new Date(o.created_at * 1000).toISOString(),
  can_cancel: ['PLACED', 'ACCEPTED'].includes(o.status),
})
async function send(method, path, body, headers = {}, signal) {
  let res
  try {
    res = await fetch(BASE + path, {
      method, signal, body: body === undefined ? undefined : JSON.stringify(body),
      headers: { 'Content-Type': 'application/json', ...(token.get() && { Authorization: `Bearer ${token.get()}` }), ...headers },
    })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new Error('Cannot reach the server. Check your connection and try again.')
  }
  if (res.ok) return res
  if (res.status === 401 && token.get()) { token.clear(); location.assign('/login') }
  const data = await res.json().catch(() => ({}))
  const detail = Array.isArray(data.detail) ? data.detail.map(x => x.msg).join('; ') : data.detail
  throw new Error(data.error?.message || detail || 'Something went wrong. Please try again.')
}
const call = async (...a) => (await send(...a)).json()

export const api = {
  login: b => call('POST', '/api/auth/login', b),
  signup: b => call('POST', '/api/auth/signup', b),
  profile: () => call('GET', '/api/profile'),
  saveProfile: b => call('PUT', '/api/profile', b),
  cart: async () => cartFrom(await call('GET', '/api/cart')),
  setQty: async (id, qty) => cartFrom(await call('POST', '/api/cart/items', { dish_id: id, quantity: qty, mode: 'set' })),
  orders: async () => ({ orders: (await call('GET', '/api/orders')).orders.map(orderFrom) }),
  order: async id => orderFrom(await call('GET', `/api/orders/${id}`)),
  cancel: async id => orderFrom(await call('POST', `/api/orders/${id}/cancel`)),
}

export async function streamChat(body, onEvent) {
  const res = await send('POST', '/api/chat', { message: body.message, ...(body.confirmation_id && {confirmation_id: body.confirmation_id}) }, { Accept: 'text/event-stream' })
  // The server performs one tool at a time; sequence numbers correlate repeated tools in this turn.
  let seq = 0, latest = null
  const finished = await readSSE(res, (type, d) => {
    if (type === 'delta') return onEvent('token', d)
    if (type === 'tool_call') {
      latest = ++seq
      return onEvent(type, { id: latest, name: d.name, args: d.arguments })
    }
    if (type === 'tool_result') {
      const result = d.result || {}
      const summary = d.error || (result.matches !== undefined ? `${result.matches} matches` :
        result.total !== undefined ? `₹${result.total} total` : result.status || 'Done')
      return onEvent(type, { id: latest, ok: d.status === 'success', summary })
    }
    if (type === 'preview') return onEvent(type, previewFrom(d))
    if (type === 'cart') return onEvent(type, cartFrom(d))
    if (type === 'order') return onEvent(type, orderFrom(d))
    onEvent(type, d)
  })
  if (!finished) throw new Error('The reply was cut off. Check your cart and orders before trying again.')
}

async function readSSE(res, onEvent) {
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = '', finished = false
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buf = (buf + value).replace(/\r\n/g, '\n')
      const blocks = buf.split('\n\n'); buf = blocks.pop()
      for (const block of blocks) {
        const lines = block.split('\n')
        const type = lines.find(l => l.startsWith('event:'))?.slice(6).trim()
        const data = lines.filter(l => l.startsWith('data:')).map(l => l.slice(5).trim()).join('\n')
        if (!type) continue
        if (type === 'done') finished = true
        onEvent(type, data ? JSON.parse(data) : {})
      }
    }
  } finally { reader.releaseLock() }
  return finished
}

// fetch rather than EventSource, so the bearer token is sent.
export async function watchOrder(id, onOrder, signal) {
  const res = await send('GET', `/api/orders/${id}/stream`, undefined, { Accept: 'text/event-stream' }, signal)
  await readSSE(res, (type, data) => type === 'order' && onOrder(orderFrom(data)))
}
