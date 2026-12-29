import React, { useState, useEffect } from 'react'
import { Plus, Search, Building2, Mail, MapPin, Globe, Phone, MoreVertical, Edit2, Trash2, X, Upload, Loader2, Check } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const VendorClients = ({ profile }) => {
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [showAddModal, setShowAddModal] = useState(false)
  const [editingClient, setEditingClient] = useState(null)
  const [saving, setSaving] = useState(false)
  const [uploadingLogo, setUploadingLogo] = useState(false)

  const [newClient, setNewClient] = useState({
    name: '',
    legal_name: '',
    email: '',
    logo_url: '',
    registration_number: '',
    address: ''
  })

  useEffect(() => {
    fetchClients()
  }, [])

  const fetchClients = async () => {
    try {
      setLoading(true)
      const { data, error } = await supabase
        .from('vendor_companies')
        .select(`
          company_id,
          companies (*)
        `)
        .eq('vendor_id', profile?.id)
      
      if (error) throw error
      
      const formattedClients = data
        ? data.map(d => d.companies).filter(c => !!c)
        : []
        
      setClients(formattedClients)
    } catch (err) {
      console.error('Error fetching clients:', err)
    } finally {
      setLoading(false)
    }
  }

  const handleSaveClient = async (e) => {
    if (e) e.preventDefault()
    
    if (!profile?.id) {
      alert("Session expired. Please log in again.")
      return
    }

    try {
      setSaving(true)
      console.log('DEBUG: Saving client...', newClient)
      
      if (editingClient) {
        const { error } = await supabase
          .from('companies')
          .update({
            name: newClient.name,
            legal_name: newClient.legal_name,
            email: newClient.email,
            logo_url: newClient.logo_url,
            registration_number: newClient.registration_number,
            address: newClient.address
          })
          .eq('id', editingClient.id)
        
        if (error) throw error
        setClients(prev => prev.map(c => c.id === editingClient.id ? { ...c, ...newClient } : c))
      } else {
        // 1. Create company
        const { data: companies, error: companyError } = await supabase
          .from('companies')
          .insert({ 
            name: newClient.name, 
            legal_name: newClient.legal_name, 
            email: newClient.email,
            logo_url: newClient.logo_url,
            registration_number: newClient.registration_number,
            address: newClient.address,
            created_by: profile.id
          })
          .select()
        
        if (companyError) throw companyError
        if (!companies || companies.length === 0) throw new Error('Company creation failed - no data returned')

        const company = companies[0]

        // 2. Link to vendor
        const { error: linkError } = await supabase
          .from('vendor_companies')
          .insert({ 
            vendor_id: profile.id, 
            company_id: company.id 
          })
        
        if (linkError) throw linkError
        setClients(prev => [...prev, company])
      }

      setShowAddModal(false)
      setEditingClient(null)
      setNewClient({
        name: '',
        legal_name: '',
        email: '',
        logo_url: '',
        registration_number: '',
        address: ''
      })
    } catch (err) {
      console.error('Error saving client:', err)
      alert(`Failed to save: ${err.message || 'Unknown database error'}`)
    } finally {
      setSaving(false)
    }
  }

  const handleDeleteClient = async (id) => {
    if (!window.confirm('Are you sure you want to remove this client?')) return
    
    try {
      const { error } = await supabase
        .from('vendor_companies')
        .delete()
        .eq('company_id', id)
        .eq('vendor_id', profile.id)
        
      if (error) throw error
      setClients(prev => prev.filter(c => c.id !== id))
    } catch (err) {
      console.error('Error deleting client:', err)
    }
  }

  const filteredClients = clients.filter(client => 
    client.name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
    client.legal_name?.toLowerCase().includes(searchTerm.toLowerCase())
  )

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8 animate-in fade-in duration-500">
      {/* Header section */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-slate-900">My Clients</h1>
          <p className="text-slate-500 mt-1">Manage and monitor your linked client companies.</p>
        </div>
        <button 
          onClick={() => {
            setEditingClient(null)
            setNewClient({ name: '', legal_name: '', email: '', logo_url: '', registration_number: '', address: '' })
            setShowAddModal(true)
          }}
          className="flex items-center gap-2 px-6 py-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl font-semibold transition-all shadow-lg shadow-emerald-200 hover:shadow-emerald-300 active:scale-95"
        >
          <Plus className="w-5 h-5" />
          Add New Client
        </button>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-2xl border border-slate-100 shadow-sm flex items-center gap-4">
          <div className="w-12 h-12 bg-emerald-100 rounded-xl flex items-center justify-center">
            <Building2 className="w-6 h-6 text-emerald-600" />
          </div>
          <div>
            <p className="text-sm font-medium text-slate-500">Total Clients</p>
            <p className="text-2xl font-bold text-slate-900">{clients.length}</p>
          </div>
        </div>
        {/* Additional stat cards could go here */}
      </div>

      {/* Main Content Area */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
        {/* Table/List Filter */}
        <div className="p-6 border-b border-slate-100 bg-slate-50/50">
          <div className="relative max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input 
              type="text"
              placeholder="Search clients by name..."
              className="w-full pl-10 pr-4 py-2 bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>

        {/* Client Grid/List */}
        <div className="p-6">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-20">
              <Loader2 className="w-10 h-10 text-emerald-600 animate-spin mb-4" />
              <p className="text-slate-500 font-medium">Loading your clients...</p>
            </div>
          ) : filteredClients.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 text-center">
              <div className="w-20 h-20 bg-slate-50 rounded-full flex items-center justify-center mb-4">
                <Building2 className="w-10 h-10 text-slate-300" />
              </div>
              <h3 className="text-lg font-semibold text-slate-900">No clients found</h3>
              <p className="text-slate-500 max-w-xs mt-1">
                {searchTerm ? "We couldn't find any clients matching your search." : "You haven't added any clients yet. Click the button above to get started."}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {filteredClients.map((client) => (
                <div key={client.id} className="group relative bg-white border border-slate-200 rounded-2xl p-6 hover:border-emerald-200 hover:shadow-xl hover:shadow-emerald-500/5 transition-all">
                  <div className="flex items-start justify-between mb-4">
                    <div className="w-16 h-16 bg-slate-50 rounded-xl border border-slate-100 flex items-center justify-center overflow-hidden">
                      {client.logo_url ? (
                        <img src={client.logo_url} alt={client.name} className="w-full h-full object-contain" />
                      ) : (
                        <Building2 className="w-8 h-8 text-slate-300" />
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <button 
                        onClick={() => {
                          setEditingClient(client)
                          setNewClient({ ...client })
                          setShowAddModal(true)
                        }}
                        className="p-2 text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 rounded-lg transition-all"
                      >
                        <Edit2 className="w-4 h-4" />
                      </button>
                      <button 
                        onClick={() => handleDeleteClient(client.id)}
                        className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-all"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                  
                  <div className="space-y-4">
                    <div>
                      <h3 className="text-lg font-bold text-slate-900 group-hover:text-emerald-700 transition-colors">{client.name}</h3>
                      <p className="text-sm text-slate-500 line-clamp-1">{client.legal_name}</p>
                    </div>

                    <div className="pt-4 border-t border-slate-50 space-y-2">
                      <div className="flex items-center gap-3 text-sm text-slate-600">
                        <Mail className="w-4 h-4 text-slate-400" />
                        <span className="truncate">{client.email || 'No email provided'}</span>
                      </div>
                      <div className="flex items-center gap-3 text-sm text-slate-600">
                        <MapPin className="w-4 h-4 text-slate-400" />
                        <span className="truncate">{client.address || 'No address provided'}</span>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Add/Edit Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 md:p-6 bg-slate-900/60 backdrop-blur-md animate-in fade-in duration-300">
          <div className="bg-white w-full max-w-2xl max-h-[90vh] rounded-[2.5rem] shadow-2xl flex flex-col overflow-hidden animate-in zoom-in-95 duration-300">
            <div className="px-8 py-6 border-b border-slate-100 flex items-center justify-between bg-white sticky top-0 z-10">
              <h2 className="text-xl font-bold text-slate-900">
                {editingClient ? 'Edit Client Details' : 'Add New Client Company'}
              </h2>
              <button 
                onClick={() => setShowAddModal(false)}
                className="p-2 hover:bg-white rounded-full transition-colors"
              >
                <X className="w-6 h-6 text-slate-400" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto custom-scrollbar">
              <form onSubmit={handleSaveClient} className="p-8">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* Logo Upload Section */}
                <div className="md:col-span-2 flex items-center gap-6 p-4 bg-slate-50 rounded-2xl border border-slate-100">
                  <div className={`w-20 h-20 rounded-xl bg-white border-2 border-dashed flex items-center justify-center relative overflow-hidden transition-all ${uploadingLogo ? 'border-emerald-500 bg-emerald-50' : 'border-slate-200 hover:border-emerald-500'}`}>
                    {uploadingLogo ? (
                      <Loader2 className="w-6 h-6 text-emerald-500 animate-spin" />
                    ) : newClient.logo_url ? (
                      <img src={newClient.logo_url} alt="Preview" className="w-full h-full object-contain" />
                    ) : (
                      <Upload className="w-6 h-6 text-slate-300" />
                    )}
                    <input 
                      type="file"
                      accept="image/*"
                      className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-20"
                      onChange={async (e) => {
                        const file = e.target.files[0]
                        if (!file) return
                        setUploadingLogo(true)
                        try {
                          const fileExt = file.name.split('.').pop()
                          const fileName = `${profile.id}-${Date.now()}.${fileExt}`
                          const filePath = `logos/${fileName}`
                          
                          const { error: uploadError } = await supabase.storage
                            .from('company-logos')
                            .upload(filePath, file, {
                              cacheControl: '3600',
                              upsert: true
                            })
                            
                          if (uploadError) throw uploadError
                          
                          const { data: { publicUrl } } = supabase.storage
                            .from('company-logos')
                            .getPublicUrl(filePath)
                            
                          setNewClient(prev => ({...prev, logo_url: publicUrl}))
                        } catch (err) {
                          console.error('Logo upload error:', err)
                          alert(err.message)
                        } finally {
                          setUploadingLogo(false)
                        }
                      }}
                    />
                  </div>
                  <div>
                    <h4 className="font-bold text-slate-900">Company Logo</h4>
                    <p className="text-sm text-slate-500">Upload the client's official logo for their slips.</p>
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700 ml-1">Display Name</label>
                  <input 
                    required
                    type="text"
                    placeholder="e.g. Acme Corp"
                    className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                    value={newClient.name}
                    onChange={(e) => setNewClient({...newClient, name: e.target.value})}
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700 ml-1">Legal Company Name</label>
                  <input 
                    required
                    type="text"
                    placeholder="e.g. Acme Solutions Pvt Ltd"
                    className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                    value={newClient.legal_name}
                    onChange={(e) => setNewClient({...newClient, legal_name: e.target.value})}
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700 ml-1">Contact Email</label>
                  <input 
                    required
                    type="email"
                    placeholder="hr@clientcompany.com"
                    className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                    value={newClient.email}
                    onChange={(e) => setNewClient({...newClient, email: e.target.value})}
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700 ml-1">Registration Number (GST/EIN)</label>
                  <input 
                    required
                    type="text"
                    placeholder="e.g. 27AAAAA0000A1Z5"
                    className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                    value={newClient.registration_number}
                    onChange={(e) => setNewClient({...newClient, registration_number: e.target.value})}
                  />
                </div>

                <div className="md:col-span-2 space-y-2">
                  <label className="text-sm font-semibold text-slate-700 ml-1">Registered Address</label>
                  <textarea 
                    required
                    rows={3}
                    placeholder="Full registered office address..."
                    className="w-full px-4 py-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all resize-none"
                    value={newClient.address}
                    onChange={(e) => setNewClient({...newClient, address: e.target.value})}
                  />
                </div>
              </div>

              <div className="flex items-center gap-4 mt-10">
                <button 
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="flex-1 px-6 py-4 bg-white border border-slate-200 text-slate-700 rounded-2xl font-bold hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button 
                  type="submit"
                  disabled={saving}
                  className="flex-2 px-12 py-4 bg-emerald-600 text-white rounded-2xl font-bold hover:bg-emerald-700 transition-all shadow-lg shadow-emerald-200 flex items-center justify-center gap-2"
                >
                  {saving ? (
                    <>
                      <Loader2 className="w-5 h-5 animate-spin" />
                      Saving...
                    </>
                  ) : (
                    <>
                      <Check className="w-5 h-5" />
                      {editingClient ? 'Update Details' : 'Create Company'}
                    </>
                  )}
                </button>
              </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default VendorClients
