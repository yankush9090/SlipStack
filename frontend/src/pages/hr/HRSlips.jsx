import React, { useState, useEffect, useMemo } from 'react'
import { FileText, Download, Calendar, IndianRupee, Search, CheckCircle2, AlertCircle } from 'lucide-react'
import { supabase } from '../../lib/supabase'
import { payrollApi, extractApiError } from '../../lib/api'

const HRSlips = ({ profile }) => {
  const [slips, setSlips] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [periodFilter, setPeriodFilter] = useState('ALL')
  const [error, setError] = useState(null)

  useEffect(() => {
    const fetchSlips = async () => {
      try {
        const { data, error: sErr } = await supabase
          .from('salary_slips')
          .select('*, employees(full_name, employee_code)')
          .eq('generated_by', profile.id)
          .order('created_at', { ascending: false })
        if (sErr) throw sErr
        setSlips(data || [])
      } catch (err) {
        setError(err.message || 'Failed to load salary slips')
      } finally {
        setLoading(false)
      }
    }
    if (profile?.id) fetchSlips()
  }, [profile?.id])

  const periods = useMemo(() => {
    const set = new Set(slips.map((s) => `${s.period_month} ${s.period_year}`))
    return ['ALL', ...Array.from(set)]
  }, [slips])

  const filteredSlips = slips.filter((slip) => {
    const periodLabel = `${slip.period_month} ${slip.period_year}`
    const matchesPeriod = periodFilter === 'ALL' || periodLabel === periodFilter
    const q = searchTerm.toLowerCase().trim()
    const matchesSearch =
      !q ||
      (slip.employees?.full_name || '').toLowerCase().includes(q) ||
      (slip.employees?.employee_code || '').toLowerCase().includes(q) ||
      periodLabel.toLowerCase().includes(q)
    return matchesPeriod && matchesSearch
  })

  const handleDownload = async (slipId) => {
    setError(null)
    try {
      const url = await payrollApi.getSlipDownloadUrl(slipId)
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setError(extractApiError(err, 'PDF file not available for download'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Salary Slips History</h1>
          <p className="text-slate-500 mt-1 text-sm">View and securely download generated employee salary slips.</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search name, ID, or month..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-10 pr-4 py-2 rounded-xl border border-slate-200 bg-white focus:ring-2 focus:ring-emerald-500 outline-none w-64 text-sm"
            />
          </div>
          <select
            value={periodFilter}
            onChange={(e) => setPeriodFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm"
          >
            {periods.map((p) => (
              <option key={p} value={p}>{p === 'ALL' ? 'All Periods' : p}</option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4" /> {error}
        </div>
      )}

      {loading ? (
        <div className="p-20 flex flex-col items-center justify-center bg-white border border-slate-200 rounded-2xl">
          <div className="w-10 h-10 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
        </div>
      ) : filteredSlips.length > 0 ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs font-bold text-slate-500 uppercase tracking-wider">
                <th className="px-6 py-4">Employee</th>
                <th className="px-6 py-4">Period</th>
                <th className="px-6 py-4 text-right">Net Amount</th>
                <th className="px-6 py-4">Generated</th>
                <th className="px-6 py-4">Reconciled</th>
                <th className="px-6 py-4 text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredSlips.map((slip) => (
                <tr key={slip.id} className="hover:bg-slate-50">
                  <td className="px-6 py-4">
                    <p className="font-bold text-slate-900">{slip.employees?.full_name || 'Unknown'}</p>
                    <p className="text-xs text-slate-400 font-mono">{slip.employees?.employee_code || '—'}</p>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2 text-slate-600 font-medium">
                      <Calendar className="w-4 h-4 text-slate-400" />
                      {slip.period_month} {slip.period_year}
                    </div>
                  </td>
                  <td className="px-6 py-4 text-right font-mono font-bold text-slate-900">
                    <span className="inline-flex items-center gap-0.5">
                      <IndianRupee className="w-3 h-3" />
                      {Number(slip.net_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-slate-500 text-xs">
                    {new Date(slip.created_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })}
                  </td>
                  <td className="px-6 py-4">
                    {slip.reconciled ? (
                      <span className="inline-flex items-center gap-1 text-emerald-700 text-xs font-bold">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">Legacy</span>
                    )}
                  </td>
                  <td className="px-6 py-4 text-right">
                    {slip.storage_path ? (
                      <button
                        onClick={() => handleDownload(slip.id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-xs font-bold"
                      >
                        <Download className="w-3.5 h-3.5" /> PDF
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">Not stored</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="p-20 text-center text-slate-400 bg-white rounded-2xl border border-slate-200">
          <FileText className="w-14 h-14 mx-auto mb-3 opacity-20" />
          <h3 className="text-lg font-bold text-slate-900 mb-1">No Records Found</h3>
          <p className="text-sm">Run a payroll batch from Bulk Upload to generate stored PDF slips.</p>
        </div>
      )}
    </div>
  )
}

export default HRSlips
