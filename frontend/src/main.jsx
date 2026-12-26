import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate } from 'react-router-dom'
import { token } from './api'
import Auth from './pages/Auth'
import Profile from './pages/Profile'
import Genie from './pages/Genie'
import { History, Order } from './pages/Orders'
import './index.css'

function Shell() {
  const go = useNavigate()
  const chat = { msgs: useState([]), busy: useState(false), id: useState(() => crypto.randomUUID())[0] }
  if (!token.get()) return <Navigate to="/login" replace />
  const link = ({ isActive }) => `px-3 py-1 rounded-md font-semibold ${isActive ? 'bg-gold text-ink' : ''}`
  return <div className="flex h-dvh flex-col">
    <header className="flex flex-wrap items-center gap-1 bg-plum px-4 py-3 text-white">
      <b className="mr-auto text-xl font-extrabold">Twiggy Genie</b>
      <nav className="order-last flex w-full justify-around sm:order-none sm:w-auto sm:gap-2">
        <NavLink end to="/" className={link}>Order food</NavLink><NavLink to="/orders" className={link}>My orders</NavLink><NavLink to="/profile" className={link}>Profile</NavLink>
      </nav>
      <button className="ml-3 underline" onClick={() => { token.clear(); go('/login') }}>Log out</button>
    </header>
    <main className="min-h-0 flex-1 overflow-y-auto">
      <Routes>
        <Route index element={<Genie chat={chat} />} />
        <Route path="orders" element={<History />} />
        <Route path="orders/:id" element={<Order />} />
        <Route path="profile" element={<Profile />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </main>
  </div>
}
createRoot(document.getElementById('root')).render(<BrowserRouter><Routes>
  <Route path="/login" element={<Auth />} /><Route path="/signup" element={<Auth signup />} /><Route path="/*" element={<Shell />} />
</Routes></BrowserRouter>)
