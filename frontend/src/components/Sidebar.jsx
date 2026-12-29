import React from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  LayoutDashboard,
  Building2,
  Users,
  FileText,
  Upload,
  Layers,
  Settings,
  LogOut,
  ChevronRight,
} from 'lucide-react'
import { supabase } from '../lib/supabase'
import { LogoIcon, LogoText } from './Logo'

const Sidebar = ({ role }) => {
  const location = useLocation()
  const normalizedRole = (role || '').toLowerCase()

  const hrLinks = [
    { name: 'Overview', icon: LayoutDashboard, path: '/hr' },
    { name: 'Company Profile', icon: Building2, path: '/hr/company' },
    { name: 'Bulk Upload', icon: Upload, path: '/hr/upload' },
    { name: 'Payroll Batches', icon: Layers, path: '/hr/batches' },
    { name: 'Employees', icon: Users, path: '/hr/employees' },
    { name: 'Salary Slips', icon: FileText, path: '/hr/slips' },
    { name: 'Settings', icon: Settings, path: '/hr/settings' },
  ]

  const vendorLinks = [
    { name: 'Overview', icon: LayoutDashboard, path: '/vendor' },
    { name: 'My Clients', icon: Building2, path: '/vendor/clients' },
    { name: 'Bulk Upload', icon: Upload, path: '/vendor/upload' },
    { name: 'Payroll Batches', icon: Layers, path: '/vendor/batches' },
    { name: 'Salary Slips', icon: FileText, path: '/vendor/slips' },
    { name: 'Settings', icon: Settings, path: '/vendor/settings' },
  ]

  const adminLinks = [
    { name: 'Dashboard', icon: LayoutDashboard, path: '/admin' },
    { name: 'Manage Users', icon: Users, path: '/admin/users' },
    { name: 'Companies', icon: Building2, path: '/admin/companies' },
    { name: 'Settings', icon: Settings, path: '/admin/settings' },
  ]

  const links =
    normalizedRole === 'super_admin' || normalizedRole === 'admin'
      ? adminLinks
      : normalizedRole === 'hr'
      ? hrLinks
      : vendorLinks

  const handleSignOut = async () => {
    try {
      await supabase.auth.signOut()
      window.location.href = '/login'
    } catch (error) {
      console.error('Sign out error:', error)
      window.location.href = '/login'
    }
  }

  return (
    <aside className="w-64 h-screen sticky top-0 bg-slate-900 text-slate-400 p-6 flex flex-col border-r border-slate-800">
      <div className="flex items-center gap-3 mb-10 px-2">
        <LogoIcon className="w-8 h-8" />
        <LogoText className="text-white font-bold text-xl" />
      </div>

      <nav className="flex-1 space-y-1.5 overflow-y-auto">
        {links.map((link) => {
          const isActive = location.pathname === link.path
          const Icon = link.icon

          return (
            <Link
              key={link.name}
              to={link.path}
              title={link.name}
              className={`
                flex items-center justify-between px-4 py-3 rounded-xl transition-all duration-200 group
                ${isActive
                  ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-600/20'
                  : 'hover:bg-slate-800 hover:text-slate-200'}
              `}
            >
              <div className="flex items-center gap-3">
                <Icon className={`w-5 h-5 ${isActive ? 'text-white' : 'text-slate-500 group-hover:text-slate-300'}`} />
                <span className="font-medium">{link.name}</span>
              </div>
              {isActive && <ChevronRight className="w-4 h-4" />}
            </Link>
          )
        })}
      </nav>

      <div className="pt-6 mt-6 border-t border-slate-800">
        <button
          onClick={handleSignOut}
          className="w-full flex items-center gap-3 px-4 py-3 rounded-xl text-slate-400 hover:bg-red-500/10 hover:text-red-500 transition-all duration-200"
        >
          <LogOut className="w-5 h-5" />
          <span className="font-medium">Sign Out</span>
        </button>
      </div>
    </aside>
  )
}

export default Sidebar
