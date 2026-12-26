import { useEffect, useState } from 'react'
import { api, watchOrder } from './api'
import { useLoad } from './ui'

// Loads an order, then follows live updates. Falls back to polling if the stream drops.
export function useOrder(id) {
  const base = useLoad(() => api.order(id), id)
  const [live, setLive] = useState(null)
  const data = live?.id === String(id) ? live : base.data
  const active = !!data && !['DELIVERED', 'CANCELLED'].includes(data.status)
  useEffect(() => {
    if (!active) return
    const stop = new AbortController()
    let timer
    const poll = () => { if (!stop.signal.aborted) { const check = () => api.order(id).then(o => { if (!stop.signal.aborted) setLive(o) }, () => {}); check(); timer = setInterval(check, 3000) } }
    watchOrder(id, o => { if (!stop.signal.aborted) setLive(o) }, stop.signal).then(poll, poll)
    return () => { stop.abort(); clearInterval(timer) }
  }, [id, active])
  const reload = async () => { const o = await api.order(id); setLive(o); await base.reload() }
  return { ...base, data, reload }
}
