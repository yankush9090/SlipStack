import React, { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { 
  User, 
  Shield, 
  Save, 
  Loader2, 
  CheckCircle,
  KeyRound,
  Eye,
  EyeOff,
  Settings as SettingsIcon,
  Database,
  CloudLightning
} from 'lucide-react'
import { supabase } from '../../lib/supabase'

const AdminSettings = ({ profile }) => {
  const [loading, setLoading] = useState(false)
  const [success, setSuccess] = useState(false)
  const [formData, setFormData] = useState({
    full_name: profile?.full_name || '',
    phone_number: profile?.phone_number || ''
  })

  // Security States
  const [showPassword, setShowPassword] = useState(false)
  const [passwords, setPasswords] = useState({ new: '', confirm: '' })

  const handleUpdateProfile = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const { error } = await supabase
        .from('profiles')
        .update({
          full_name: formData.full_name,
          phone_number: formData.phone_number,
          updated_at: new Date().toISOString()
        })
        .eq('id', profile.id)

      if (error) throw error
      setSuccess(true)
      setTimeout(() => setSuccess(false), 3000)
    } catch (err) {
      console.error(err)
      alert('Failed to update profile')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-5xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">System Settings</h1>
        <p className="text-slate-500 mt-1">Configure global platform parameters and your administrator profile.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-8">
          {/* Admin Profile */}
          <section className="glass rounded-2xl overflow-hidden">
            <div className="p-6 border-b border-slate-100 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-purple-50 flex items-center justify-center text-purple-600">
                <Shield className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-slate-900">Administrator Profile</h3>
            </div>
            
            <form onSubmit={handleUpdateProfile} className="p-6 space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="space-y-2">
                  <label className="text-[10px] font-bold text-slate-400 uppercase tracking-widest ml-1">Admin Name</label>
                  <input 
                    type="text"
                    className="input-field"
                    value={formData.full_name}
                    onChange={(e) => setFormData({...formData, full_name: e.target.value})}
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-[10px] font-bold text-slate-400 uppercase tracking-widest ml-1">Contact Phone</label>
                  <input 
                    type="text"
                    className="input-field"
                    value={formData.phone_number}
                    onChange={(e) => setFormData({...formData, phone_number: e.target.value})}
                  />
                </div>
              </div>
              <div className="flex items-center justify-end pt-4">
                {success && <span className="mr-4 text-emerald-600 text-sm font-bold flex items-center gap-1"><CheckCircle className="w-4 h-4"/> Saved</span>}
                <button type="submit" className="px-6 py-2 bg-purple-600 text-white rounded-xl font-bold hover:bg-purple-700 transition-all flex items-center gap-2">
                  {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                  Update Admin Profile
                </button>
              </div>
            </form>
          </section>

          {/* System Config (Visual Only for now) */}
          <section className="glass rounded-2xl overflow-hidden opacity-80">
            <div className="p-6 border-b border-slate-100 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-slate-50 flex items-center justify-center text-slate-600">
                <SettingsIcon className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-slate-900">Global Configuration</h3>
            </div>
            <div className="p-6 space-y-6">
              <div className="flex items-center justify-between p-4 bg-slate-50 rounded-xl border border-slate-100">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-white flex items-center justify-center text-amber-500 shadow-sm">
                    <CloudLightning className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-slate-900">Maintenance Mode</p>
                    <p className="text-xs text-slate-500">Temporarily disable all HR and Vendor logins.</p>
                  </div>
                </div>
                <div className="w-12 h-6 bg-slate-200 rounded-full relative cursor-not-allowed">
                  <div className="absolute left-1 top-1 w-4 h-4 bg-white rounded-full shadow-sm" />
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* Right Col */}
        <div className="space-y-6">
          <div className="glass p-6 rounded-2xl bg-slate-900 text-white">
            <h4 className="font-bold text-lg mb-4 flex items-center gap-2">
              <Database className="w-5 h-5 text-purple-400" /> Infrastructure
            </h4>
            <div className="space-y-4">
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Database Engine</span>
                <span className="text-emerald-400 font-mono text-xs">PostgreSQL 15</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Storage Cluster</span>
                <span className="text-emerald-400 font-mono text-xs">Supabase S3</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-slate-400">Auth Service</span>
                <span className="text-emerald-400 font-mono text-xs">GoTrue v2.0</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default AdminSettings
