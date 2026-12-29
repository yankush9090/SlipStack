import React from 'react'
import { motion } from 'framer-motion'
import { ShieldAlert, LogOut, MessageCircle } from 'lucide-react'
import { supabase } from '../lib/supabase'

const AccountPaused = () => {
  const handleLogout = async () => {
    await supabase.auth.signOut()
    window.location.href = '/login'
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <motion.div 
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="max-w-md w-full glass p-10 text-center space-y-6"
      >
        <div className="w-20 h-20 bg-amber-100 rounded-full flex items-center justify-center mx-auto text-amber-600">
          <ShieldAlert className="w-10 h-10" />
        </div>
        
        <div className="space-y-2">
          <h1 className="text-2xl font-bold text-slate-900">Account Suspended</h1>
          <p className="text-slate-500">
            Your access to the SlipStack platform has been temporarily paused by a system administrator.
          </p>
        </div>

        <div className="bg-slate-50 p-4 rounded-xl text-left border border-slate-100">
          <p className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">Common Reasons</p>
          <ul className="text-sm text-slate-600 space-y-2">
            <li>• Pending verification documents</li>
            <li>• Terms of Service review</li>
            <li>• Subscription billing issues</li>
          </ul>
        </div>

        <div className="flex flex-col gap-3 pt-4">
          <button className="w-full py-3 bg-slate-900 text-white rounded-xl font-bold flex items-center justify-center gap-2 hover:bg-slate-800 transition-all">
            <MessageCircle className="w-4 h-4" /> Contact Support
          </button>
          <button 
            onClick={handleLogout}
            className="w-full py-3 bg-white border border-slate-200 text-slate-600 rounded-xl font-bold flex items-center justify-center gap-2 hover:bg-slate-50 transition-all"
          >
            <LogOut className="w-4 h-4" /> Log Out
          </button>
        </div>
      </motion.div>
    </div>
  )
}

export default AccountPaused
