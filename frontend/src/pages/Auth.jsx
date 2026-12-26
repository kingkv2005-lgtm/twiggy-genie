import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, token } from '../api'
import { Error_ } from '../ui'
export default function Auth({ signup }) {
  const go = useNavigate()
  const [error, setError] = useState(''), [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault(); setBusy(true); setError('')
    try {
      const r = await api[signup ? 'signup' : 'login'](Object.fromEntries(new FormData(e.target)))
      token.set(r.token); go(signup ? '/profile' : '/')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const field = (name, label, type = 'text') => <label className="block font-semibold">{label}<input className="field" name={name} type={type} required minLength={name === 'password' && signup ? 8 : undefined} /></label>
  return <div className="grid min-h-dvh md:grid-cols-2">
    <div className="flex flex-col justify-center bg-plum p-8 text-white md:p-16">
      <h1 className="text-4xl font-extrabold md:text-6xl">Twiggy Genie</h1>
      <p className="mt-3 text-xl">Say what you’re craving, your budget and what to avoid. Check the order, then confirm.</p>
    </div>
    <form key={String(signup)} onSubmit={submit} className="m-auto w-full max-w-sm space-y-3 p-6">
      <h2 className="text-2xl font-extrabold">{signup ? 'Create your account' : 'Log in'}</h2>
      {signup && field('name', 'Name')}{field('email', 'Email', 'email')}{field('password', 'Password', 'password')}
      <Error_ msg={error} />
      <button className="btn w-full" disabled={busy}>{busy ? 'Please wait…' : signup ? 'Sign up' : 'Log in'}</button>
      <p>{signup ? 'Already have an account? ' : 'New here? '}<Link className="underline" to={signup ? '/login' : '/signup'}>{signup ? 'Log in' : 'Sign up'}</Link></p>
    </form>
  </div>
}
