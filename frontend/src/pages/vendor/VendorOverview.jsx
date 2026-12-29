import React, { useState, useEffect } from 'react'
import { 
  Building2, 
  Users, 
  FileText, 
  TrendingUp, 
  Activity,
  ArrowRight,
  Clock,
  CheckCircle2,
  AlertCircle,
  Loader2
} from 'lucide-react'
import { supabase } from '../../lib/supabase'
import { Link } from 'react-router-dom'

const VendorOverview = ({ profile }) => {
  const [stats, setStats] = useState({
    totalClients: 0,
    totalEmployees: 0,
    slipsGenerated: 0,
    activeAlerts: 0
  })
  const [loading, setLoading] = useState(true)
  const [recentActivity, setRecentActivity] = useState([])

  useEffect(() => {
    fetchDashboardData()
  }, [])

  const fetchDashboardData = async () => {
    try {
      setLoading(true)
      
      // Scope counts explicitly to this vendor's linked companies (defense in depth on top of RLS)
      const { data: linked } = await supabase
        .from('vendor_companies')
        .select('company_id')
        .eq('vendor_id', profile?.id)
      const companyIds = (linked || []).map((r) => r.company_id).filter(Boolean)

      if (companyIds.length === 0) {
        setStats({ totalClients: 0, totalEmployees: 0, slipsGenerated: 0, activeAlerts: 0 })
        setRecentActivity([])
        return
      }

      const [employeesRes, slipsRes] = await Promise.all([
        supabase.from('employees').select('*', { count: 'exact', head: true }).in('company_id', companyIds),
        supabase.from('salary_slips').select('*', { count: 'exact', head: true }).in('company_id', companyIds),
      ])

      // Fetch actual recent activity scoped to linked companies
      const { data: activity } = await supabase
        .from('salary_slips')
        .select(`
          id,
          period_month,
          period_year,
          created_at,
          status,
          employee:employees(full_name)
        `)
        .in('company_id', companyIds)
        .order('created_at', { ascending: false })
        .limit(5)

      setStats({
        totalClients: companyIds.length,
        totalEmployees: employeesRes.count || 0,
        slipsGenerated: slipsRes.count || 0,
        activeAlerts: 0
      })
      
      setRecentActivity(activity || [])
    } catch (err) {
      console.error('Error fetching dashboard data:', err)
    } finally {
      setLoading(false)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-[calc(100vh-200px)]">
        <Loader2 className="w-8 h-8 text-emerald-600 animate-spin" />
      </div>
    )
  }

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8 animate-in fade-in duration-500">
      {/* Welcome Section */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-slate-900">Welcome back, {profile?.full_name?.split(' ')[0]}!</h1>
          <p className="text-slate-500 mt-1">Manage your multi-company payroll operations from a single pane of glass.</p>
        </div>
        <div className="flex items-center gap-2 px-4 py-2 bg-white border border-slate-200 rounded-xl shadow-sm">
          <Clock className="w-4 h-4 text-slate-400" />
          <span className="text-sm font-medium text-slate-600">Last updated: Just now</span>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {[
          { label: 'Total Clients', value: stats.totalClients, icon: Building2, color: 'text-blue-600', bg: 'bg-blue-50', trend: '+12% this month' },
          { label: 'Total Employees', value: stats.totalEmployees, icon: Users, color: 'text-purple-600', bg: 'bg-purple-50', trend: '+5% this month' },
          { label: 'Slips Generated', value: stats.slipsGenerated, icon: FileText, color: 'text-emerald-600', bg: 'bg-emerald-50', trend: 'Lifetime total' },
          { label: 'Active Alerts', value: stats.activeAlerts, icon: AlertCircle, color: 'text-orange-600', bg: 'bg-orange-50', trend: 'No issues found' },
        ].map((stat, i) => (
          <div key={i} className="bg-white p-6 rounded-2xl border border-slate-100 shadow-sm hover:shadow-md transition-all group">
            <div className="flex items-start justify-between mb-4">
              <div className={`${stat.bg} p-3 rounded-xl transition-colors group-hover:scale-110 duration-300`}>
                <stat.icon className={`w-6 h-6 ${stat.color}`} />
              </div>
              <TrendingUp className="w-4 h-4 text-emerald-500" />
            </div>
            <div className="space-y-1">
              <p className="text-sm font-medium text-slate-500">{stat.label}</p>
              <p className="text-2xl font-bold text-slate-900">{stat.value}</p>
            </div>
            <div className="mt-4 pt-4 border-t border-slate-50">
              <p className="text-xs text-slate-400 font-medium">{stat.trend}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Recent Activity */}
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
            <div className="p-6 border-b border-slate-50 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="w-5 h-5 text-emerald-600" />
                <h2 className="font-bold text-slate-900">Recent Activity</h2>
              </div>
              <Link to="/vendor/clients" className="text-sm font-semibold text-emerald-600 hover:text-emerald-700 flex items-center gap-1 group">
                View all <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </Link>
            </div>
            <div className="divide-y divide-slate-50">
              {recentActivity.length === 0 ? (
                <div className="p-10 text-center text-slate-500 italic">No recent payroll activity recorded.</div>
              ) : recentActivity.map((activity) => (
                <div key={activity.id} className="p-6 flex items-center justify-between hover:bg-slate-50/50 transition-colors">
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 bg-slate-50 rounded-full flex items-center justify-center">
                      <FileText className="w-5 h-5 text-slate-400" />
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900">Slip Generated - {activity.employee?.full_name}</p>
                      <p className="text-sm text-slate-500">{activity.period_month} {activity.period_year}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 px-3 py-1 bg-emerald-50 text-emerald-700 rounded-full text-xs font-bold">
                    <CheckCircle2 className="w-3 h-3" />
                    {activity.status?.toUpperCase() || 'COMPLETED'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Quick Actions */}
        <div className="space-y-6">
          <div className="bg-slate-900 rounded-2xl p-6 text-white shadow-xl relative overflow-hidden group">
            <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:scale-150 transition-transform duration-700">
              <Activity className="w-32 h-32" />
            </div>
            <h2 className="text-xl font-bold mb-2">Need help?</h2>
            <p className="text-slate-400 text-sm mb-6 leading-relaxed">Check out our knowledge base or reach out to your account manager for assistance with complex payroll scenarios.</p>
            <button className="w-full py-3 bg-white/10 hover:bg-white/20 rounded-xl font-bold text-sm transition-all backdrop-blur-sm">
              Contact Support
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default VendorOverview
