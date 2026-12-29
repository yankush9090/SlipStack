import React, { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { 
  User, 
  Mail, 
  Phone, 
  Shield, 
  Bell, 
  Save, 
  Loader2, 
  CheckCircle,
  KeyRound,
  Eye,
  EyeOff
} from 'lucide-react'
import { supabase } from '../../lib/supabase'

const HRSettings = ({ profile }) => {
  const [loading, setLoading] = useState(false)
  const [success, setSuccess] = useState(false)
  const [formData, setFormData] = useState({
    full_name: profile?.full_name || '',
    phone_number: profile?.phone_number || '',
    email: profile?.email || ''
  })

  // Security States
  const [showPassword, setShowPassword] = useState(false)
  const [passwords, setPasswords] = useState({
    new: '',
    confirm: ''
  })

  useEffect(() => {
    if (profile) {
      setFormData({
        full_name: profile.full_name || '',
        phone_number: profile.phone_number || '',
        email: profile.email || ''
      })
    }
  }, [profile])

  const handleUpdateProfile = async (e) => {
    e.preventDefault()
    setLoading(true)
    setSuccess(false)
    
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
      console.error('Error updating profile:', err)
      alert('Failed to update profile')
    } finally {
      setLoading(false)
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    if (passwords.new !== passwords.confirm) {
      alert("Passwords don't match!")
      return
    }

    setLoading(true)
    try {
      const { error } = await supabase.auth.updateUser({ 
        password: passwords.new 
      })
      if (error) throw error
      alert('Password updated successfully!')
      setPasswords({ new: '', confirm: '' })
    } catch (err) {
      console.error('Error changing password:', err)
      alert(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-4xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Account Settings</h1>
        <p className="text-slate-500 mt-1">Manage your personal information and security preferences.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left Col: Forms */}
        <div className="lg:col-span-2 space-y-8">
          {/* Profile Section */}
          <section className="glass rounded-2xl overflow-hidden">
            <div className="p-6 border-b border-slate-100 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-emerald-50 flex items-center justify-center text-emerald-600">
                <User className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-slate-900">Personal Information</h3>
            </div>
            
            <form onSubmit={handleUpdateProfile} className="p-6 space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-400 uppercase tracking-wider ml-1">Full Name</label>
                  <div className="relative">
                    <User className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input 
                      type="text"
                      className="input-field pl-10"
                      value={formData.full_name}
                      onChange={(e) => setFormData({...formData, full_name: e.target.value})}
                      placeholder="Enter your full name"
                      required
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-400 uppercase tracking-wider ml-1">Phone Number</label>
                  <div className="relative">
                    <Phone className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input 
                      type="tel"
                      className="input-field pl-10"
                      value={formData.phone_number}
                      onChange={(e) => setFormData({...formData, phone_number: e.target.value})}
                      placeholder="+91 00000 00000"
                    />
                  </div>
                </div>

                <div className="space-y-2 md:col-span-2 opacity-60">
                  <label className="text-xs font-bold text-slate-400 uppercase tracking-wider ml-1">Email Address (Primary)</label>
                  <div className="relative">
                    <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input 
                      type="email"
                      className="input-field pl-10 bg-slate-50 cursor-not-allowed"
                      value={profile?.email || 'user@example.com'}
                      disabled
                    />
                  </div>
                  <p className="text-[10px] text-slate-400 ml-1 italic">Email address is linked to your login and cannot be changed here.</p>
                </div>
              </div>

              <div className="flex items-center justify-between pt-4">
                {success && (
                  <motion.div 
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    className="flex items-center gap-2 text-emerald-600 text-sm font-bold"
                  >
                    <CheckCircle className="w-4 h-4" /> Changes saved!
                  </motion.div>
                )}
                <button 
                  type="submit"
                  disabled={loading}
                  className="ml-auto px-6 py-2.5 bg-emerald-600 text-white rounded-xl font-bold flex items-center gap-2 hover:bg-emerald-700 transition-all shadow-lg shadow-emerald-600/20 disabled:opacity-50"
                >
                  {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                  Save Changes
                </button>
              </div>
            </form>
          </section>

          {/* Security Section */}
          <section className="glass rounded-2xl overflow-hidden border-amber-100">
            <div className="p-6 border-b border-slate-100 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-amber-50 flex items-center justify-center text-amber-600">
                <Shield className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-slate-900">Security & Password</h3>
            </div>
            
            <form onSubmit={handleChangePassword} className="p-6 space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-400 uppercase tracking-wider ml-1">New Password</label>
                  <div className="relative">
                    <KeyRound className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input 
                      type={showPassword ? "text" : "password"}
                      className="input-field pl-10"
                      value={passwords.new}
                      onChange={(e) => setPasswords({...passwords, new: e.target.value})}
                      placeholder="Minimum 6 characters"
                    />
                    <button 
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-400 uppercase tracking-wider ml-1">Confirm New Password</label>
                  <div className="relative">
                    <KeyRound className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <input 
                      type={showPassword ? "text" : "password"}
                      className="input-field pl-10"
                      value={passwords.confirm}
                      onChange={(e) => setPasswords({...passwords, confirm: e.target.value})}
                      placeholder="Repeat password"
                    />
                  </div>
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button 
                  type="submit"
                  disabled={loading || !passwords.new}
                  className="px-6 py-2.5 bg-slate-900 text-white rounded-xl font-bold flex items-center gap-2 hover:bg-slate-800 transition-all disabled:opacity-30"
                >
                  Update Password
                </button>
              </div>
            </form>
          </section>
        </div>

        {/* Right Col: Info Cards */}
        <div className="space-y-6">
          <div className="glass p-6 rounded-2xl bg-emerald-600 text-white">
            <h4 className="font-bold text-lg mb-2">HR Account</h4>
            <p className="text-emerald-100 text-sm leading-relaxed">
              You are currently logged in as a Company Administrator. You have full control over your employees and payroll cycles.
            </p>
            <div className="mt-6 pt-6 border-t border-emerald-500/30 flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-white/20 flex items-center justify-center font-bold text-white uppercase">
                {profile?.full_name?.charAt(0)}
              </div>
              <div>
                <p className="font-bold text-sm leading-tight">{profile?.full_name}</p>
                <p className="text-[10px] text-emerald-200 uppercase tracking-widest mt-0.5">Verified HR Manager</p>
              </div>
            </div>
          </div>

          <div className="glass p-6 rounded-2xl border-dashed border-slate-200">
            <h4 className="font-bold text-slate-900 mb-4 flex items-center gap-2">
              <Bell className="w-4 h-4 text-slate-400" /> Notifications
            </h4>
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-sm text-slate-600">Email on processing</span>
                <div className="w-10 h-5 bg-emerald-500 rounded-full relative">
                  <div className="absolute right-0.5 top-0.5 w-4 h-4 bg-white rounded-full shadow-sm" />
                </div>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-slate-600">Marketing updates</span>
                <div className="w-10 h-5 bg-slate-200 rounded-full relative">
                  <div className="absolute left-0.5 top-0.5 w-4 h-4 bg-white rounded-full shadow-sm" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default HRSettings
