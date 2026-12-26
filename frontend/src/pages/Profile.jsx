import { useState } from 'react'
import { api } from '../api'
import { useLoad, Loading, Error_ } from '../ui'
export default function Profile() {
  const { data, loading, error, reload } = useLoad(api.profile)
  const [geo, setGeo] = useState(null)
  const [note, setNote] = useState(''), [fail, setFail] = useState(''), [busy, setBusy] = useState(false)
  if (loading) return <Loading />
  if (!data) return <div className="p-4"><Error_ msg={error} retry={reload} /></div>
  async function save(e) {
    e.preventDefault(); setBusy(true); setNote(''); setFail('')
    const f = Object.fromEntries(new FormData(e.target))
    try {
      await api.saveProfile({ city: f.city, diet: f.diet, address: f.address, allergens: new FormData(e.target).getAll('allergens'), lat: geo?.lat ?? (f.city === data.city ? data.lat : null), lng: geo?.lng ?? (f.city === data.city ? data.lng : null), budget: Number(f.budget) })
      setNote('Profile saved')
    } catch (err) { setFail(err.message) } finally { setBusy(false) }
  }
  const field = (name, label, value, props) => <label className="block font-semibold">{label}<input className="field" name={name} defaultValue={value ?? ''} {...props} /></label>
  return <form onSubmit={save} className="mx-auto max-w-lg space-y-3 p-4">
    <h1 className="text-2xl font-extrabold">Your profile</h1>
    {field('address', 'Delivery address', data.address, { required: true })}
    <label className="block font-semibold">City<select className="field" name="city" aria-label="City" defaultValue={data.city || ''} required><option value="" disabled>Choose your city</option>
      {['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune'].map(c => <option key={c}>{c}</option>)}</select></label>
    <button type="button" className="btn2" onClick={() => navigator.geolocation.getCurrentPosition(p => { setGeo({ lat: p.coords.latitude, lng: p.coords.longitude }); setNote('Location added. Save your profile to keep it.') }, () => setFail('Could not get your location. Allow location access and try again.'))}>Use my current location for delivery times</button>
    <label className="block font-semibold">Diet<select className="field" name="diet" aria-label="Diet" defaultValue={data.diet || 'veg'}>
      <option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option>
    </select></label>
    <fieldset><legend className="font-semibold">Allergens to avoid</legend>
      {["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"].map(a => <label key={a} className="mr-4 inline-block capitalize"><input type="checkbox" name="allergens" value={a} defaultChecked={data.allergens?.includes(a)} /> {a.replaceAll('_', ' ')}</label>)}
    </fieldset>
    {field('budget', 'Usual budget per order (₹)', data.budget, { type: 'number', min: 1, max: 100000, required: true })}
    <p className="text-sm opacity-70">Changing your profile clears the current cart so food can be checked against your new preferences.</p>
    <Error_ msg={fail} />
    <button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button> <span role="status" className="text-veg">{note}</span>
  </form>
}
