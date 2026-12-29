import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Users, Shield, ShieldAlert, UserCheck, Pause, Play, Trash2, Search, Loader2 } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const AdminUsers = () => {
  const [loading, setLoading] = useState(true)
  const [users, setUsers] = useState([])
  const [searchTerm, setSearchTerm] = useState('')
  const [activeTab, setActiveTab] = useState('HR') // 'HR' or 'vendor'
  const [actionLoading, setActionLoading] = useState(null)

  useEffect(() => {
    fetchUsers()
  }, [])

  const fetchUsers = async () => {
    setLoading(true)
    const timeoutId = setTimeout(() => {
      setLoading(false);
    }, 5000);

    try {
      const { data, error } = await supabase
        .from('profiles')
        .select('*')
        .order('created_at', { ascending: false })
      
      clearTimeout(timeoutId);
      if (error) throw error
      setUsers(data)
    } catch (err) {
      console.error('Error fetching users:', err)
      alert('Failed to fetch users')
    } finally {
      clearTimeout(timeoutId);
      setLoading(false)
    }
  }

  const handleTogglePause = async (user) => {
    setActionLoading(user.id)
    try {
      const { error } = await supabase
        .from('profiles')
        .update({ is_paused: !user.is_paused })
        .eq('id', user.id)
      
      if (error) throw error
      
      // Update local state
      setUsers(users.map(u => u.id === user.id ? { ...u, is_paused: !u.is_paused } : u))
    } catch (err) {
      console.error('Error toggling pause:', err)
      alert('Failed to update user status')
    } finally {
      setActionLoading(null)
    }
  }

  const handleDelete = async (userId) => {
    if (!window.confirm('Are you sure you want to delete this user? This will remove their profile and access.')) return
    
    setActionLoading(userId)
    try {
      const { error } = await supabase
        .from('profiles')
        .delete()
        .eq('id', userId)
      
      if (error) throw error
      
      setUsers(users.filter(u => u.id !== userId))
    } catch (err) {
      console.error('Error deleting user:', err)
      alert('Failed to delete user. They might have dependent data.')
    } finally {
      setActionLoading(null)
    }
  }

  const filteredUsers = users.filter(u => {
    const matchesSearch = u.full_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
                         u.role?.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesTab = u.role?.toLowerCase() === activeTab.toLowerCase();
    return matchesSearch && matchesTab;
  })

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-end">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">User Management</h1>
          <p className="text-slate-500 mt-1">Manage system access for HR Managers and Vendors.</p>
        </div>
        
        <div className="flex gap-3">
          <button 
            onClick={fetchUsers}
            className="px-4 py-2 bg-white border border-slate-200 text-slate-600 rounded-lg text-sm font-bold hover:bg-slate-50 transition-all flex items-center gap-2"
          >
            <Loader2 className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Sub-Tabs */}
      <div className="flex gap-1 border-b border-slate-200">
        <button
          onClick={() => setActiveTab('HR')}
          className={`px-6 py-3 text-sm font-bold transition-all border-b-2 ${
            activeTab === 'HR' 
            ? 'border-emerald-500 text-emerald-600 bg-emerald-50/50' 
            : 'border-transparent text-slate-500 hover:text-slate-700 hover:bg-slate-50'
          }`}
        >
          HR Managers
        </button>
        <button
          onClick={() => setActiveTab('vendor')}
          className={`px-6 py-3 text-sm font-bold transition-all border-b-2 ${
            activeTab === 'vendor' 
            ? 'border-emerald-500 text-emerald-600 bg-emerald-50/50' 
            : 'border-transparent text-slate-500 hover:text-slate-700 hover:bg-slate-50'
          }`}
        >
          Vendors
        </button>
      </div>

      <div className="glass overflow-hidden rounded-2xl">
        <div className="p-6 border-b border-slate-100 flex items-center justify-between">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input 
              type="text" 
              placeholder={`Search ${activeTab === 'HR' ? 'HR Managers' : 'Vendors'}...`}
              className="pl-10 pr-4 py-2 bg-slate-50 border-slate-200 focus:bg-white focus:border-emerald-500 rounded-lg text-sm outline-none transition-all w-72 border"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-slate-50 text-slate-500 uppercase text-xs font-bold tracking-wider">
              <tr>
                <th className="px-6 py-4">Full Name</th>
                <th className="px-6 py-4">Role</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Created At</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && users.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-20 text-center">
                    <Loader2 className="w-8 h-8 animate-spin mx-auto text-emerald-600" />
                  </td>
                </tr>
              ) : filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-20 text-center text-slate-400">
                    No {activeTab === 'HR' ? 'HR Managers' : 'Vendors'} found.
                  </td>
                </tr>
              ) : (
                filteredUsers.map((user) => (
                  <tr key={user.id} className="hover:bg-slate-50/50 transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-full bg-slate-100 flex items-center justify-center text-slate-500 font-bold text-xs uppercase">
                          {user.full_name?.charAt(0) || 'U'}
                        </div>
                        <span className="font-bold text-slate-900">{user.full_name}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span className={`px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                        user.role === 'super_admin' ? 'bg-purple-100 text-purple-600' :
                        user.role === 'vendor' ? 'bg-blue-100 text-blue-600' :
                        'bg-emerald-100 text-emerald-600'
                      }`}>
                        {user.role}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      {user.is_paused ? (
                        <span className="flex items-center gap-1.5 text-amber-600 text-xs font-bold">
                          <Pause className="w-3 h-3 fill-amber-600" />
                          Paused
                        </span>
                      ) : (
                        <span className="flex items-center gap-1.5 text-emerald-600 text-xs font-bold">
                          <UserCheck className="w-3 h-3" />
                          Active
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-500">
                      {new Date(user.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        {user.role !== 'super_admin' && (
                          <>
                            <button 
                              disabled={actionLoading === user.id}
                              onClick={() => handleTogglePause(user)}
                              className={`p-2 rounded-lg transition-all ${
                                user.is_paused 
                                ? 'text-emerald-500 bg-emerald-50 hover:bg-emerald-100' 
                                : 'text-slate-400 hover:text-amber-500 hover:bg-amber-50'
                              }`} 
                              title={user.is_paused ? "Resume Account" : "Pause Account"}
                            >
                              {actionLoading === user.id ? <Loader2 className="w-4 h-4 animate-spin" /> : (user.is_paused ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />)}
                            </button>
                            <button 
                              disabled={actionLoading === user.id}
                              onClick={() => handleDelete(user.id)}
                              className="p-2 text-slate-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all" 
                              title="Delete User"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </>
                        )}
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

export default AdminUsers
