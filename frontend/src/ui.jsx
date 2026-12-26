import { useCallback, useEffect, useState } from 'react'
export const inr = n => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0 }).format(n ?? 0)
export function useLoad(fn, key) {
  const [s, set] = useState({ loading: true })
  const reload = useCallback(() => fn().then(data => set({ data }), e => set(p => ({ data: p.data, error: e.message }))), [key])
  useEffect(() => { set({ loading: true }); reload() }, [reload])
  return { ...s, reload, setData: data => set({ data }) }
}
export const Loading = () => <p role="status" className="p-6 text-center opacity-60">Loading…</p>
export const Empty = ({ children }) => <div className="p-8 text-center opacity-70">{children}</div>
export const Error_ = ({ msg, retry }) => msg ? <div role="alert" className="my-2 rounded-lg bg-red-50 p-3 text-bad">{msg} {retry && <button className="underline" onClick={retry}>Try again</button>}</div> : null
export const Lines = ({ d }) => <div className="space-y-1">
  {d.items?.map(i => <p key={i.item_id} className="flex justify-between gap-3"><span>{i.qty} × {i.name}</span><span>{inr(i.qty * i.unit_price)}</span></p>)}
  <p className="border-t border-line pt-2 text-sm opacity-70">No extra delivery fees in this demo.</p>
  <p className="flex justify-between text-lg font-extrabold"><span>Total</span><span>{inr(d.total)}</span></p>
</div>
