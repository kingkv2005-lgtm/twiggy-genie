import { useEffect, useRef, useState } from 'react'
import { Tracker } from './Orders'
import { api, streamChat } from '../api'
import { useLoad, inr, Lines, Loading, Empty, Error_ } from '../ui'

const IDEAS = ['Veg dinner for two under ₹400', 'Something light without peanuts', 'Spicy food under ₹300', 'A light Jain meal']
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition

function IdeaButtons({ ask, disabled, welcome = false }) {
  return <div className={`flex flex-wrap gap-2 ${welcome ? 'mt-4 justify-center' : 'mt-2'}`}>
    {IDEAS.map(idea => <button key={idea} type="button" className="btn2 text-sm" disabled={disabled} onClick={() => ask(idea)}>{idea}</button>)}
  </div>
}

export default function Genie({ chat }) {
  const [msgs, setMsgs] = chat.msgs, [busy, setBusy] = chat.busy
  const [text, setText] = useState(''), [open, setOpen] = useState(false)
  const [preview, setPreview] = useState(null), [fail, setFail] = useState(''), [working, setWorking] = useState(false)
  const [phase, setPhase] = useState(1), [aloud, setAloud] = useState(false), [listening, setListening] = useState(false)
  const cart = useLoad(api.cart), end = useRef()
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [msgs])
  useEffect(() => { if (!busy) cart.reload() }, [busy])

  const patch = fn => setMsgs(m => [...m.slice(0, -1), fn(m.at(-1))])
  async function ask(message, confirmationId = null) {
    if (!message.trim() || busy || working) return
    setBusy(true); setText(''); setFail(''); if (message.trim().toLowerCase() !== 'yes') { setPreview(null); setPhase(1) }
    let reply = ''
    setMsgs(m => [...m, { me: true, text: message }, { text: '', tools: [] }])
    try {
      await streamChat({ message, confirmation_id: confirmationId }, (type, d) => {
        if (type === 'token') reply += d.text
        if (type === 'order') setMsgs(m => [...m.slice(0, -1), { orderId: d.id }, m.at(-1)])
        if (type === 'token') patch(x => ({ ...x, text: x.text + d.text }))
        if (type === 'tool_call') patch(x => ({ ...x, tools: [...x.tools, d] }))
        if (type === 'tool_result') patch(x => ({ ...x, tools: x.tools.map(t => t.id === d.id ? { ...t, ...d } : t) }))
        if (type === 'preview') { setPreview(d); setPhase(1); setOpen(true) }
        if (type === 'cart') cart.setData(d)
        if (type === 'done') {
          if (d.message) { reply = d.message; patch(x => ({...x, text: d.message})) }
          if (!d.awaiting_confirmation) { setPreview(null); setPhase(1); setOpen(false) }
          else setPhase(d.confirmation_phase || 1)
        }
        if (type === 'error') patch(x => ({ ...x, error: d.message }))
      })
    } catch (e) { patch(x => ({ ...x, error: e.message })); setPreview(null); setPhase(1) }
    if (aloud && reply && window.speechSynthesis) speechSynthesis.speak(new SpeechSynthesisUtterance(reply))
    setBusy(false)
  }
  function listen() {
    const r = new Speech(); r.onerror = () => { setListening(false); setFail('Speech recognition is unavailable. Try typing instead.') }; r.lang = 'en-IN'
    r.onresult = e => setText(e.results[0][0].transcript)
    r.onend = () => setListening(false)
    try { setListening(true); r.start() } catch { setListening(false); setFail('Speech recognition is unavailable.') }
  }
  async function act(fn) {
    setWorking(true); setFail('')
    try { await fn() } catch (e) { setFail(e.message) }
    setWorking(false)
  }
  const change = (id, qty) => act(async () => { setPreview(null); await api.setQty(id, qty); await cart.reload() })
  const review = () => ask('Preview my cart')
  const confirm = () => ask('yes', preview.confirmation_id)
  const c = cart.data, count = c?.items.reduce((s, i) => s + i.qty, 0) || 0

  return <div className="mx-auto flex h-full max-w-6xl md:gap-4 md:p-4">
    <section className={`min-w-0 flex-1 flex-col p-3 md:flex md:p-0 ${open ? 'hidden' : 'flex'}`}>
      <div className="flex-1 space-y-3 overflow-y-auto pb-3" aria-live="polite">
        {!msgs.length && <Empty><h1 className="text-2xl font-extrabold">What would you like to eat?</h1>
          <IdeaButtons ask={ask} disabled={busy || working} welcome /></Empty>}
        {msgs.map((m, i) => m.orderId ? <Tracker key={i} id={m.orderId} /> : <div key={i} className={m.me ? 'ml-auto w-fit max-w-[85%] rounded-xl bg-plum px-4 py-2 text-white' : 'max-w-[90%] space-y-2'}>
          {m.tools?.length > 0 && <details className="rounded-lg border border-line bg-white px-3 py-2 text-sm">
            <summary className="cursor-pointer font-semibold">What Genie checked ({m.tools.length})</summary>
            {m.tools.map(t => <div key={t.id} className="mt-2 border-t border-line pt-2">
              <p><b>{t.name.replaceAll('_', ' ')}</b>: <span className={t.ok === false ? 'text-bad' : 'text-veg'}>{t.summary || (busy && i === msgs.length - 1 ? 'Working…' : 'No result received')}</span></p>
              {Object.entries(t.args || {}).map(([k, v]) => <p key={k} className="opacity-70">{k.replaceAll('_', ' ')}: {typeof v === 'object' ? JSON.stringify(v) : String(v)}</p>)}
            </div>)}
          </details>}
          <p className={`whitespace-pre-wrap ${m.me ? '' : 'rounded-xl bg-white p-3 border border-line'}`}>{m.text || (!m.me && busy && i === msgs.length - 1 && 'Thinking…')}</p>
          <Error_ msg={m.error} />
        </div>)}
        <div ref={end} />
      </div>
      {msgs.length > 0 && c && !count && !preview && !busy && !working && <details open className="mb-3 rounded-xl border border-line bg-white px-3 py-2">
        <summary className="cursor-pointer text-sm font-semibold text-plum">New order <span className="font-normal text-ink">· Quick ideas</span></summary>
        <IdeaButtons ask={ask} disabled={busy || working} />
      </details>}
      <label className="mb-2 text-sm"><input type="checkbox" checked={aloud} onChange={e => { setAloud(e.target.checked); window.speechSynthesis?.cancel() }} /> Read replies aloud</label>
      <form className="flex gap-2" onSubmit={e => { e.preventDefault(); ask(text) }}>
        <input className="field !mt-0" aria-label="Message Genie" placeholder="Tell Genie what you want" value={text} onChange={e => setText(e.target.value)} />
        {Speech && <button type="button" className="btn2" disabled={listening} onClick={listen}>{listening ? 'Listening…' : 'Speak'}</button>}
        <button className="btn" disabled={busy || working || !text.trim()}>Send</button>
      </form>
      <button className="btn2 mt-2 md:hidden" onClick={() => setOpen(true)}>View cart ({count}){c && `, ${inr(c.total)}`}</button>
    </section>

    <aside className={`box w-full overflow-y-auto md:block md:w-80 ${open ? 'block' : 'hidden'}`}>
      <button className="btn2 mb-3 md:hidden" onClick={() => setOpen(false)}>Back to chat</button>
      <h2 className="text-xl font-extrabold">{preview ? 'Check your order' : 'Your cart'}</h2>
      <Error_ msg={fail || cart.error} retry={cart.reload} />
      {cart.loading && <Loading />}
      {preview ? <div className="space-y-3">
        <Lines d={preview} />
        {preview.eta_minutes && <p>Arrives in about {preview.eta_minutes} minutes</p>}
        <p className="text-sm"><b>Deliver to</b><br />{preview.address || "City-centre estimate (no address saved)"} · {preview.city}</p>
        {preview.restaurant && <p className="text-sm opacity-70">From {preview.restaurant}</p>}
        {preview.warnings?.map(w => <p key={w} className="rounded-lg bg-amber-50 p-2">{w}</p>)}
        {phase === 2 && <p className="rounded-lg bg-amber-50 p-3 font-semibold">Please confirm the extra spend one more time.</p>}
        <button className="btn w-full" disabled={working || busy} onClick={confirm}>{busy ? 'Checking…' : phase === 2 ? `Approve extra spend, ${inr(preview.total)}` : `Confirm order, ${inr(preview.total)}`}</button>
        <button className="btn2 w-full" disabled={working || busy} onClick={() => ask('no')}>Keep editing</button>
      </div> : c && (c.items.length ? <div className="space-y-3">
        <p className="opacity-70">{c.restaurant}</p>
        {c.items.map(i => <div key={i.item_id} className="flex items-center gap-2">
          <span className="flex-1">{i.name}<br /><small>{inr(i.unit_price)} each</small></span>
          {[-1, 1].map(n => <button key={n} className={`btn2 w-9 ${n > 0 ? 'order-3' : ''}`} disabled={working || busy} aria-label={`${n > 0 ? 'Add' : 'Remove'} one ${i.name}`} onClick={() => change(i.item_id, i.qty + n)}>{n > 0 ? '+' : '−'}</button>)}
          <b className="order-2">{i.qty}</b>
        </div>)}
        <Lines d={{ fees: c.fees, total: c.total }} />
        <button className="btn w-full" disabled={working || busy} onClick={review}>Review order</button>
      </div> : <Empty>Your cart is empty. Ask Genie for a dish to get started.</Empty>)}
    </aside>
  </div>
}
