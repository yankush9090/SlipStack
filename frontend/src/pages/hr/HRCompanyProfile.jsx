import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Building2, Save, Lock, Unlock, Upload, Loader2, CheckCircle } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const HRCompanyProfile = ({ profile }) => {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [company, setCompany] = useState(null)
  const [isEditing, setIsEditing] = useState(false)
  
  const [formData, setFormData] = useState({
    name: '',
    legal_name: '',
    registration_number: '',
    address: '',
    phone: '',
    email: '',
    website: '',
    logo_url: ''
  })

  useEffect(() => {
    fetchCompany()
  }, [])

  const fetchCompany = async () => {
    try {
      const { data, error } = await supabase
        .from('companies')
        .select('*')
        .eq('created_by', profile.id)
        .maybeSingle()
      
      if (error) throw error
      
      if (data) {
        setCompany(data)
        setFormData(data)
        if (data.is_locked) setIsEditing(false)
        else setIsEditing(true)
      } else {
        setIsEditing(true)
      }
    } catch (err) {
      console.error('Error fetching company:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    
    try {
      let targetCompanyId = company?.id
      if (company) {
        const { error } = await supabase
          .from('companies')
          .update({ ...formData, updated_at: new Date() })
          .eq('id', company.id)
        if (error) throw error
      } else {
        const { data, error } = await supabase
          .from('companies')
          .insert({ ...formData, created_by: profile.id })
          .select()
          .single()
        if (error) throw error
        setCompany(data)
        targetCompanyId = data.id
      }
      setIsEditing(false)
      if (targetCompanyId) {
        await handleLock(true, targetCompanyId)
      }
    } catch (err) {
      alert(err.message)
    } finally {
      setSaving(false)
    }
  }

  const handleLock = async (shouldLock, overrideId = null) => {
    const id = overrideId || company?.id
    if (!id) return
    try {
      const { error } = await supabase
        .from('companies')
        .update({ 
          is_locked: shouldLock,
          locked_by: shouldLock ? profile.id : null,
          locked_at: shouldLock ? new Date() : null
        })
        .eq('id', id)
      if (error) throw error
      setCompany((prev) => (prev ? { ...prev, is_locked: shouldLock } : prev))
      if (shouldLock) setIsEditing(false)
    } catch (err) {
      alert(err.message)
    }
  }

  const fileInputRef = React.useRef(null)

  const handleLogoUpload = async (e) => {
    const file = e.target.files[0]
    if (!file) return

    setSaving(true)
    try {
      const fileExt = file.name.split('.').pop()
      const fileName = `${Math.random()}.${fileExt}`
      const filePath = `logos/${fileName}`

      const { error: uploadError } = await supabase.storage
        .from('company-logos')
        .upload(filePath, file)

      if (uploadError) throw uploadError

      const { data: { publicUrl } } = supabase.storage
        .from('company-logos')
        .getPublicUrl(filePath)

      setFormData({ ...formData, logo_url: publicUrl })
    } catch (err) {
      alert('Error uploading logo: ' + err.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="flex justify-center py-20"><Loader2 className="animate-spin text-emerald-600" /></div>

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div className="flex justify-between items-end">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Company Profile</h1>
          <p className="text-slate-500 mt-1">Manage your professional business details for salary slips.</p>
        </div>
        
        {company && (
          <button 
            type="button"
            onClick={() => company.is_locked ? handleLock(false) : handleLock(true)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg font-bold transition-all ${company.is_locked ? 'bg-amber-50 text-amber-600 border border-amber-200' : 'bg-emerald-50 text-emerald-600 border border-emerald-200'}`}
          >
            {company.is_locked ? <Lock className="w-4 h-4" /> : <Unlock className="w-4 h-4" />}
            {company.is_locked ? 'Unlock to Edit' : 'Lock Details'}
          </button>
        )}
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        <div className="glass p-8 rounded-2xl space-y-8">
          {/* Logo Section */}
          <div className="flex items-center gap-8 border-b border-slate-100 pb-8">
            <input 
              type="file" 
              ref={fileInputRef} 
              className="hidden" 
              accept="image/*"
              onChange={handleLogoUpload}
            />
            <div 
              onClick={() => !company?.is_locked && fileInputRef.current?.click()}
              className="w-24 h-24 rounded-2xl bg-slate-100 border-2 border-dashed border-slate-300 flex items-center justify-center relative overflow-hidden group cursor-pointer"
            >
              {formData.logo_url ? (
                <img src={formData.logo_url} alt="Logo" className="w-full h-full object-contain" />
              ) : (
                <Building2 className="w-8 h-8 text-slate-400" />
              )}
              {!company?.is_locked && (
                <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                  <Upload className="w-6 h-6 text-white" />
                </div>
              )}
            </div>
            <div>
              <h3 className="font-bold text-slate-900 text-lg">Company Logo</h3>
              <p className="text-sm text-slate-500">Upload your professional logo for branded slips.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <label className="text-sm font-medium text-slate-700">Display Name</label>
              <input 
                type="text" 
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500" 
                placeholder="e.g. Acme Corp"
                value={formData.name}
                onChange={(e) => setFormData({...formData, name: e.target.value})}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-slate-700">Legal Company Name</label>
              <input 
                type="text" 
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500" 
                placeholder="e.g. Acme Solutions Pvt Ltd"
                value={formData.legal_name}
                onChange={(e) => setFormData({...formData, legal_name: e.target.value})}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-slate-700">Official Phone</label>
              <input 
                type="tel" 
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500" 
                placeholder="+1 (555) 000-0000"
                value={formData.phone}
                onChange={(e) => setFormData({...formData, phone: e.target.value})}
              />
            </div>

            <div className="md:col-span-2 space-y-2">
              <label className="text-sm font-medium text-slate-700">Registered Address</label>
              <textarea 
                rows="3"
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500 py-3" 
                placeholder="Full official address..."
                value={formData.address}
                onChange={(e) => setFormData({...formData, address: e.target.value})}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-slate-700">Contact Email</label>
              <input 
                type="email" 
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500" 
                placeholder="hr@company.com"
                value={formData.email}
                onChange={(e) => setFormData({...formData, email: e.target.value})}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-slate-700">Website</label>
              <input 
                type="url" 
                disabled={company?.is_locked}
                className="input-field disabled:bg-slate-50 disabled:text-slate-500" 
                placeholder="https://company.com"
                value={formData.website}
                onChange={(e) => setFormData({...formData, website: e.target.value})}
              />
            </div>
          </div>
        </div>

        <div className="flex justify-end gap-4">
          {!company?.is_locked && (
            <button 
              disabled={saving}
              type="submit" 
              className="btn-primary flex items-center gap-2"
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              Save Company Profile
            </button>
          )}
        </div>
      </form>
      
      {company?.is_locked && (
        <motion.div 
          initial={{ opacity: 0 }} 
          animate={{ opacity: 1 }}
          className="flex items-center gap-3 p-4 bg-emerald-50 text-emerald-700 rounded-xl border border-emerald-100"
        >
          <CheckCircle className="w-5 h-5" />
          <p className="text-sm font-medium">Your company profile is saved and locked for security. It will be used for all future salary slips.</p>
        </motion.div>
      )}
    </div>
  )
}

export default HRCompanyProfile
