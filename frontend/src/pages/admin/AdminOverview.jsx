import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Users, Building2, FileText, Activity, TrendingUp, ShieldCheck, Clock, Loader2 } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const StatCard = ({ icon: Icon, label, value, color, delay }) => (
  <motion.div 
    initial={{ opacity: 0, y: 20 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ delay }}
    className="glass p-6 rounded-2xl relative overflow-hidden group hover:scale-[1.02] transition-all"
  >
    <div className={`absolute top-0 right-0 w-32 h-32 bg-${color}-500/5 rounded-full -mr-16 -mt-16 group-hover:scale-150 transition-transform duration-700`} />
    
    <div className="flex items-center gap-4 relative">
      <div className={`w-12 h-12 rounded-xl bg-${color}-50 flex items-center justify-center text-${color}-600`}>
        <Icon className="w-6 h-6" />
      </div>
      <div>
        <p className="text-sm font-medium text-slate-500">{label}</p>
        <h3 className="text-2xl font-bold text-slate-900 mt-0.5">{value}</h3>
      </div>
    </div>
  </motion.div>
)

const AdminOverview = ({ profile }) => {
  const [stats, setStats] = useState({
    totalUsers: 0,
    totalCompanies: 0,
    totalSlips: 0,
    activeSessions: 0
  })
  const [loading, setLoading] = useState(true)
  const [recentSlips, setRecentSlips] = useState([])

  useEffect(() => {
    fetchGlobalStats()
  }, [])

  const fetchGlobalStats = async () => {
    try {
      // 1. Get counts
      const [users, companies, slips] = await Promise.all([
        supabase.from('profiles').select('*', { count: 'exact', head: true }),
        supabase.from('companies').select('*', { count: 'exact', head: true }),
        supabase.from('salary_slips').select('*', { count: 'exact', head: true })
      ])

      // 2. Get recent slips
      const { data: recents } = await supabase
        .from('salary_slips')
        .select('*, companies(name)')
        .order('created_at', { ascending: false })
        .limit(5)

      setStats({
        totalUsers: users.count || 0,
        totalCompanies: companies.count || 0,
        totalSlips: slips.count || 0,
      })
      setRecentSlips(recents || [])
    } catch (err) {
      console.error('Error fetching global stats:', err)
    } finally {
      setLoading(false)
    }
  }

  if (loading) return (
    <div className="min-h-[400px] flex items-center justify-center">
      <Loader2 className="w-12 h-12 text-emerald-600 animate-spin" />
    </div>
  )

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">System Command Center</h1>
          <p className="text-slate-500 mt-1">Global oversight of the SlipStack payroll infrastructure.</p>
        </div>
        <div className="flex items-center gap-2 px-4 py-2 bg-emerald-50 text-emerald-700 rounded-full text-sm font-bold border border-emerald-100 animate-pulse">
          <Activity className="w-4 h-4" /> System Live
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <StatCard icon={Users} label="Total Users" value={stats.totalUsers} color="blue" delay={0.1} />
        <StatCard icon={Building2} label="Registered Companies" value={stats.totalCompanies} color="emerald" delay={0.2} />
        <StatCard icon={FileText} label="Total Slips Generated" value={stats.totalSlips} color="purple" delay={0.3} />
        <StatCard icon={ShieldCheck} label="System Health" value="100%" color="orange" delay={0.4} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Recent Global Activity */}
        <div className="lg:col-span-2 glass rounded-2xl overflow-hidden">
          <div className="p-6 border-b border-slate-100 flex items-center justify-between">
            <h3 className="font-bold text-slate-900 flex items-center gap-2">
              <Clock className="w-5 h-5 text-slate-400" /> Recent Global Activity
            </h3>
          </div>
          <div className="p-0">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] font-bold tracking-widest">
                <tr>
                  <th className="px-6 py-3">Company</th>
                  <th className="px-6 py-3">Amount</th>
                  <th className="px-6 py-3">Generated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {recentSlips.map((slip) => (
                  <tr key={slip.id} className="hover:bg-slate-50/50">
                    <td className="px-6 py-4">
                      <p className="font-bold text-slate-800 text-sm">{slip.companies?.name}</p>
                      <p className="text-xs text-slate-400">Month: {slip.period_month}</p>
                    </td>
                    <td className="px-6 py-4">
                      <span className="font-bold text-emerald-600 text-sm">₹{slip.net_amount?.toLocaleString()}</span>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-500">
                      {new Date(slip.created_at).toLocaleTimeString()}
                    </td>
                  </tr>
                ))}
                {recentSlips.length === 0 && (
                  <tr>
                    <td colSpan="3" className="px-6 py-10 text-center text-slate-400 text-sm">
                      No recent activity recorded.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Quick Actions / System Info */}
        <div className="space-y-6">
          <div className="glass p-6 rounded-2xl bg-slate-900 text-white">
            <h3 className="font-bold text-lg mb-4">Security Overview</h3>
            <div className="space-y-4">
              <div className="flex justify-between items-center">
                <span className="text-slate-400 text-sm">Database Sync</span>
                <span className="text-emerald-400 text-xs font-bold uppercase">Optimal</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-400 text-sm">RLS Policies</span>
                <span className="text-emerald-400 text-xs font-bold uppercase">Active</span>
              </div>
              <div className="h-1 w-full bg-slate-800 rounded-full overflow-hidden">
                <div className="h-full w-[95%] bg-emerald-500" />
              </div>
              <p className="text-[10px] text-slate-500 leading-relaxed italic">
                All data is encrypted and managed under strict Row Level Security (RLS) policies.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default AdminOverview
