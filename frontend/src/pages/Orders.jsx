import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { useOrder } from '../useOrder'
import { useLoad, inr, Lines, Loading, Empty, Error_ } from '../ui'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const label = s => (s[0] + s.slice(1).toLowerCase()).replaceAll('_', ' ')
const date = d => new Date(d).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

export function History() {
  const { data, loading, error, reload } = useLoad(api.orders)
  return <div className="mx-auto max-w-2xl space-y-3 p-4">
    <h1 className="text-2xl font-extrabold">My orders</h1>
    {loading && <Loading />}<Error_ msg={error} retry={reload} />
    {data && !data.orders.length && <Empty>No orders yet. <Link className="underline" to="/">Order something</Link></Empty>}
    {data?.orders.map(o => <Link key={o.id} to={`/orders/${o.id}`} className="box flex justify-between gap-3">
      <span><b>{o.restaurant}</b><br />{date(o.created_at)}</span><span className="text-right"><b>{inr(o.total)}</b><br />{label(o.status)}</span>
    </Link>)}
  </div>
}

export function Order() {
  const { id } = useParams()
  const { data: o, loading, error, reload } = useOrder(id)
  const [ask, setAsk] = useState(false), [busy, setBusy] = useState(false), [fail, setFail] = useState('')
  if (loading) return <Loading />
  if (!o) return <div className="p-4"><Error_ msg={error} retry={reload} /></div>
  async function cancel() {
    setBusy(true); setFail('')
    try { await api.cancel(id); await reload(); setAsk(false) } catch (e) { setFail(e.message) }
    setBusy(false)
  }
  return <div className="mx-auto max-w-lg space-y-4 p-4">
    <h1 className="text-2xl font-extrabold">Order #{o.id}: {label(o.status)}</h1>
    {o.eta_minutes && !['DELIVERED', 'CANCELLED'].includes(o.status) && <p>Estimated delivery time: {o.eta_minutes} minutes</p>}
    <Error_ msg={fail || error} />
    {o.status !== 'CANCELLED' && <ol className="box">{STEPS.map((s, i) => { const done = i <= STEPS.indexOf(o.status)
      return <li key={s} aria-current={s === o.status ? 'step' : undefined} className={`border-l-4 py-2 pl-3 ${done ? 'border-veg font-semibold' : 'border-line opacity-50'}`}>{label(s)}</li> })}</ol>}
    <div className="box"><b>{o.restaurant}</b><Lines d={o} /></div>
    {o.can_cancel && (ask ? <div className="box space-x-2"><p className="mb-2">Cancel this order?</p>
      <button className="btn !bg-bad" disabled={busy} onClick={cancel}>{busy ? 'Cancelling…' : 'Cancel order'}</button>
      <button className="btn2" onClick={() => setAsk(false)}>Keep order</button></div>
      : <button className="btn2 text-bad" onClick={() => setAsk(true)}>Cancel order</button>)}
  </div>
}

export function Tracker({ id }) {
  const { data: o } = useOrder(id)
  return <p className="box" role="status">{o ? <>Order #{o.id}: <b>{label(o.status)}</b>. </> : 'Order placed. '}<Link className="underline" to={`/orders/${id}`}>Track order</Link></p>
}
