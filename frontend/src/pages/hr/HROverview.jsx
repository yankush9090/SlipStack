import React, { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { Link } from 'react-router-dom'
import { Building2, FileCheck, TrendingUp, FileText, ArrowRight, IndianRupee } from 'lucide-react'
import { supabase } from '../../lib/supabase'

const HROverview = ({ profile }) => {
  const [recentSlips, setRecentSlips] = useState([])
  const [loading, setLoading] = useState(true)
  const [stats, setStats] = useState({
    slipsCount: '0',
    monthlyTotal: '₹0',
    companyStatus: 'Active'
  })

  useEffect(() => {
    fetchDashboardData()
  }, [])

  const fetchDashboardData = async () => {
    const timeoutId = setTimeout(() => {
      setLoading(false);
    }, 5000);

    try {
      // Fetch recent slips
      const { data: slips, error: slipsError } = await supabase
        .from('salary_slips')
        .select(`
          *,
          employees (full_name)
        `)
        .eq('generated_by', profile.id)
        .order('created_at', { ascending: false })
        .limit(5)

      if (slipsError) throw slipsError
      clearTimeout(timeoutId);
      setRecentSlips(slips || [])

      // Calculate stats using optimized count
      const { count: slipsCount, error: countError } = await supabase
        .from('salary_slips')
        .select('*', { count: 'exact', head: true })
        .eq('generated_by', profile.id)

      if (countError) throw countError

      // Get total disbursed (still needs a select for summing in frontend as Supabase REST has no SUM)
      const { data: amounts } = await supabase
        .from('salary_slips')
        .select('net_amount')
        .eq('generated_by', profile.id)

      const totalAmount = amounts?.reduce((acc, curr) => acc + (curr.net_amount || 0), 0) || 0
      
      setStats({
        slipsCount: slipsCount?.toString() || '0',
        monthlyTotal: `₹${totalAmount.toLocaleString('en-IN')}`,
        companyStatus: 'Active'
      })

    } catch (err) {
      console.error('Dashboard fetch error:', err)
    } finally {
      clearTimeout(timeoutId);
      setLoading(false)
    }
  }

  const statItems = [
    { name: 'Company Status', value: stats.companyStatus, icon: Building2, color: 'bg-emerald-500', trend: 'Verified' },
    { name: 'Slips Generated', value: stats.slipsCount, icon: FileCheck, color: 'bg-purple-500', trend: 'Lifetime' },
    { name: 'Total Disbursed', value: stats.monthlyTotal, icon: TrendingUp, color: 'bg-orange-500', trend: 'All Time' },
  ]

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Welcome back, {profile?.full_name.split(' ')[0]}!</h1>
        <p className="text-slate-500 mt-1">Here's what's happening with your payroll today.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {statItems.map((stat, i) => (
          <motion.div 
            key={stat.name}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm hover:shadow-md transition-all"
          >
            <div className="flex justify-between items-start mb-4">
              <div className={`p-3 rounded-xl ${stat.color} text-white shadow-lg shadow-current/20`}>
                <stat.icon className="w-6 h-6" />
              </div>
              <span className="text-xs font-bold px-2 py-1 rounded-full bg-slate-50 text-slate-500">
                {stat.trend}
              </span>
            </div>
            <h3 className="text-slate-500 text-sm font-medium">{stat.name}</h3>
            <p className="text-2xl font-bold text-slate-900 mt-1">{stat.value}</p>
          </motion.div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 p-8 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-lg font-bold text-slate-900">Recent Payroll Activity</h2>
            <Link to="/hr/slips" className="text-emerald-600 text-sm font-bold hover:underline">View All</Link>
          </div>
          
          {loading ? (
            <div className="py-10 flex justify-center">
              <div className="w-8 h-8 border-3 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
            </div>
          ) : recentSlips.length > 0 ? (
            <div className="space-y-4">
              {recentSlips.map((slip) => (
                <div key={slip.id} className="flex items-center justify-between p-4 rounded-xl border border-slate-50 hover:bg-slate-50 transition-all">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center text-slate-500">
                      <FileText className="w-5 h-5" />
                    </div>
                    <div>
                      <p className="font-bold text-slate-900">{slip.employees?.full_name}</p>
                      <p className="text-[10px] text-slate-500 font-medium">
                        {slip.period_month} {slip.period_year} • <span className="text-rose-500">Expires: {new Date(slip.expires_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}</span>
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="font-bold text-slate-900 flex items-center gap-1">
                      <IndianRupee className="w-3 h-3" />
                      {slip.net_amount?.toLocaleString()}
                    </p>
                    <p className="text-[10px] text-emerald-600 font-bold uppercase tracking-wider">{slip.status}</p>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 text-slate-400">
              <FileText className="w-12 h-12 mb-4 opacity-20" />
              <p>No recent activity found.</p>
            </div>
          )}
        </div>

        <div className="p-8 rounded-2xl bg-slate-900 text-white shadow-xl shadow-slate-900/20 relative overflow-hidden h-full">
          <div className="relative z-10">
            <h2 className="text-lg font-bold mb-2 text-white">Quick Actions</h2>
            <p className="text-slate-400 text-sm mb-8">Generate slips instantly using bulk upload.</p>
            
            <div className="space-y-3">
              <Link to="/hr/upload" className="w-full py-4 px-4 bg-emerald-600 hover:bg-emerald-500 rounded-xl font-bold transition-all flex items-center justify-between group text-white">
                Generate Salary Slips
                <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </Link>
            </div>
          </div>
          
          <div className="absolute bottom-[-20%] right-[-10%] w-40 h-40 bg-emerald-500/20 rounded-full blur-[50px]" />
        </div>
      </div>
    </div>
  )
}

export default HROverview
