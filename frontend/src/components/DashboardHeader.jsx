import React from 'react'
import { Bell, Search, User } from 'lucide-react'

const DashboardHeader = ({ title, profile }) => {
  return (
    <header className="h-20 border-b border-slate-200 bg-white/50 backdrop-blur-sm flex items-center justify-between px-8 sticky top-0 z-30">
      <div>
        <h2 className="text-xl font-bold text-slate-900">{title}</h2>
      </div>

      <div className="flex items-center gap-6">
        <div className="relative hidden md:block">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input 
            type="text" 
            placeholder="Search records..." 
            className="pl-10 pr-4 py-2 bg-slate-100 border-transparent focus:bg-white focus:border-emerald-500 rounded-lg text-sm outline-none transition-all w-64"
          />
        </div>

        <button className="relative p-2 text-slate-500 hover:bg-slate-100 rounded-lg transition-colors">
          <Bell className="w-5 h-5" />
          <span className="absolute top-2 right-2 w-2 h-2 bg-red-500 rounded-full border-2 border-white"></span>
        </button>

        <div className="h-8 w-[1px] bg-slate-200 mx-2"></div>

        <div className="flex items-center gap-3">
          <div className="text-right hidden sm:block">
            <p className="text-sm font-bold text-slate-900 leading-none">{profile?.full_name}</p>
            <p className="text-xs text-slate-500 mt-1 capitalize">{profile?.role}</p>
          </div>
          <div className="w-10 h-10 rounded-full bg-emerald-100 border-2 border-emerald-500/20 flex items-center justify-center text-emerald-700 font-bold">
            {profile?.full_name?.charAt(0) || 'U'}
          </div>
        </div>
      </div>
    </header>
  )
}

export default DashboardHeader
