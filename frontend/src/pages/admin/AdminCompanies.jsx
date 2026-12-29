import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Building2, Search, Trash2, Pause, Play, Loader2, Globe, Phone, Mail, MapPin } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const AdminCompanies = () => {
  const [loading, setLoading] = useState(true)
  const [companies, setCompanies] = useState([])
  const [searchTerm, setSearchTerm] = useState('')
  const [actionLoading, setActionLoading] = useState(null)

  useEffect(() => {
    fetchCompanies()
  }, [])

  const fetchCompanies = async () => {
    setLoading(true)
    const timeoutId = setTimeout(() => {
      setLoading(false);
    }, 5000);

    try {
      const { data, error } = await supabase
        .from('companies')
        .select('*')
        .order('created_at', { ascending: false })
      
      clearTimeout(timeoutId);
      if (error) throw error
      setCompanies(data)
    } catch (err) {
      console.error('Error fetching companies:', err)
      alert('Failed to fetch companies')
    } finally {
      clearTimeout(timeoutId);
      setLoading(false)
    }
  }

  const handleTogglePause = async (company) => {
    setActionLoading(company.id)
    try {
      const { error } = await supabase
        .from('companies')
        .update({ is_paused: !company.is_paused })
        .eq('id', company.id)
      
      if (error) throw error
      
      setCompanies(companies.map(c => c.id === company.id ? { ...c, is_paused: !c.is_paused } : c))
    } catch (err) {
      console.error('Error toggling pause:', err)
      alert('Failed to update company status')
    } finally {
      setActionLoading(null)
    }
  }

  const handleDelete = async (companyId) => {
    if (!window.confirm('Are you sure you want to delete this company? All associated employees and salary slips will be lost.')) return
    
    setActionLoading(companyId)
    try {
      const { error } = await supabase
        .from('companies')
        .delete()
        .eq('id', companyId)
      
      if (error) throw error
      
      setCompanies(companies.filter(c => c.id !== companyId))
    } catch (err) {
      console.error('Error deleting company:', err)
      alert('Failed to delete company. Ensure all dependent records are handled.')
    } finally {
      setActionLoading(null)
    }
  }

  const filteredCompanies = companies.filter(c => 
    c.name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
    c.email?.toLowerCase().includes(searchTerm.toLowerCase())
  )

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-end">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Registered Companies</h1>
          <p className="text-slate-500 mt-1">Manage all organizations and their access levels.</p>
        </div>
        
        <button 
          onClick={fetchCompanies}
          className="px-4 py-2 bg-white border border-slate-200 text-slate-600 rounded-lg text-sm font-bold hover:bg-slate-50 transition-all flex items-center gap-2"
        >
          <Loader2 className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="glass overflow-hidden rounded-2xl">
        <div className="p-6 border-b border-slate-100 flex items-center justify-between">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input 
              type="text" 
              placeholder="Search companies by name or email..." 
              className="pl-10 pr-4 py-2 bg-slate-50 border-slate-200 focus:bg-white focus:border-emerald-500 rounded-lg text-sm outline-none transition-all w-80 border"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-slate-50 text-slate-500 uppercase text-xs font-bold tracking-wider">
              <tr>
                <th className="px-6 py-4">Company Details</th>
                <th className="px-6 py-4">Contact Info</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Registered</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && companies.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-20 text-center">
                    <Loader2 className="w-8 h-8 animate-spin mx-auto text-emerald-600" />
                  </td>
                </tr>
              ) : filteredCompanies.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-20 text-center text-slate-400">
                    No companies found matching your search.
                  </td>
                </tr>
              ) : (
                filteredCompanies.map((company) => (
                  <tr key={company.id} className="hover:bg-slate-50/50 transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-4">
                        {company.logo_url ? (
                          <img src={company.logo_url} alt="" className="w-10 h-10 rounded-lg object-cover bg-slate-50 border border-slate-100" />
                        ) : (
                          <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center text-slate-400">
                            <Building2 className="w-5 h-5" />
                          </div>
                        )}
                        <div>
                          <p className="font-bold text-slate-900">{company.name}</p>
                          <p className="text-xs text-slate-500 flex items-center gap-1">
                            <MapPin className="w-3 h-3" /> {company.address || 'No address'}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="space-y-1">
                        {company.email && (
                          <p className="text-xs text-slate-600 flex items-center gap-1.5">
                            <Mail className="w-3 h-3" /> {company.email}
                          </p>
                        )}
                        {company.phone && (
                          <p className="text-xs text-slate-600 flex items-center gap-1.5">
                            <Phone className="w-3 h-3" /> {company.phone}
                          </p>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      {company.is_paused ? (
                        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-amber-50 text-amber-600 text-[10px] font-bold uppercase tracking-wider border border-amber-100">
                          <Pause className="w-3 h-3 fill-amber-600" />
                          Paused
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full bg-emerald-50 text-emerald-600 text-[10px] font-bold uppercase tracking-wider border border-emerald-100">
                          <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                          Active
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(company.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        <button 
                          disabled={actionLoading === company.id}
                          onClick={() => handleTogglePause(company)}
                          className={`p-2 rounded-lg transition-all ${
                            company.is_paused 
                            ? 'text-emerald-500 bg-emerald-50 hover:bg-emerald-100 ring-1 ring-emerald-200' 
                            : 'text-slate-400 hover:text-amber-500 hover:bg-amber-50 hover:ring-1 hover:ring-amber-200'
                          }`} 
                          title={company.is_paused ? "Resume Access" : "Pause Access"}
                        >
                          {actionLoading === company.id ? <Loader2 className="w-4 h-4 animate-spin" /> : (company.is_paused ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />)}
                        </button>
                        <button 
                          disabled={actionLoading === company.id}
                          onClick={() => handleDelete(company.id)}
                          className="p-2 text-slate-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all hover:ring-1 hover:ring-red-200" 
                          title="Delete Company"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

export default AdminCompanies
