import React, { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  Download,
  Eye,
  Loader2,
  Search,
  Users,
  X,
} from 'lucide-react'
import { supabase } from '../../lib/supabase'
import { payrollApi, extractApiError } from '../../lib/api'

function formatINR(val) {
  return Number(val || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const HREmployees = ({ profile }) => {
  const [companyId, setCompanyId] = useState(null)
  const [employees, setEmployees] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [departmentFilter, setDepartmentFilter] = useState('ALL')
  const [selectedEmployee, setSelectedEmployee] = useState(null)
  const [employeeSlips, setEmployeeSlips] = useState([])
  const [slipsLoading, setSlipsLoading] = useState(false)

  useEffect(() => {
    const load = async () => {
      setLoading(true)
      setError(null)
      try {
        const { data: comp, error: compErr } = await supabase
          .from('companies')
          .select('id')
          .eq('created_by', profile.id)
          .maybeSingle()
        if (compErr) throw compErr
        if (!comp) {
          setEmployees([])
          return
        }
        setCompanyId(comp.id)

        const { data: empRows, error: empErr } = await supabase
          .from('employees')
          .select('*')
          .eq('company_id', comp.id)
          .order('full_name', { ascending: true })
        if (empErr) throw empErr
        setEmployees(empRows || [])
      } catch (err) {
        setError(err.message || 'Failed to load employees')
      } finally {
        setLoading(false)
      }
    }
    if (profile?.id) load()
  }, [profile?.id])

  const departments = useMemo(() => {
    const set = new Set()
    employees.forEach((e) => {
      if (e.department) set.add(e.department)
    })
    return ['ALL', ...Array.from(set).sort()]
  }, [employees])

  const filtered = useMemo(() => {
    const q = searchTerm.toLowerCase().trim()
    return employees.filter((e) => {
      const matchesDept = departmentFilter === 'ALL' || e.department === departmentFilter
      const matchesSearch =
        !q ||
        (e.full_name || '').toLowerCase().includes(q) ||
        (e.employee_code || '').toLowerCase().includes(q) ||
        (e.designation || '').toLowerCase().includes(q)
      return matchesDept && matchesSearch
    })
  }, [employees, searchTerm, departmentFilter])

  const openEmployeeDetail = async (emp) => {
    setSelectedEmployee(emp)
    setSlipsLoading(true)
    try {
      const { data, error: sErr } = await supabase
        .from('salary_slips')
        .select('*')
        .eq('employee_id', emp.id)
        .order('created_at', { ascending: false })
      if (sErr) throw sErr
      setEmployeeSlips(data || [])
    } catch (err) {
      setError(err.message || 'Failed to load employee payroll history')
    } finally {
      setSlipsLoading(false)
    }
  }

  const toggleStatus = async (emp) => {
    const nextStatus = (emp.status || 'active') === 'active' ? 'inactive' : 'active'
    try {
      const { error: uErr } = await supabase
        .from('employees')
        .update({ status: nextStatus, updated_at: new Date().toISOString() })
        .eq('id', emp.id)
      if (uErr) throw uErr
      setEmployees((prev) => prev.map((e) => (e.id === emp.id ? { ...e, status: nextStatus } : e)))
      if (selectedEmployee?.id === emp.id) {
        setSelectedEmployee({ ...selectedEmployee, status: nextStatus })
      }
    } catch (err) {
      setError(err.message || 'Failed to update status (verify migration 01_payroll_automation_upgrade.sql is applied)')
    }
  }

  const downloadSlip = async (slipId) => {
    try {
      const url = await payrollApi.getSlipDownloadUrl(slipId)
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setError(extractApiError(err, 'PDF download unavailable'))
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Employees</h1>
        <p className="text-slate-500 mt-1 text-sm">Directory synced from validated payroll batches with individual slip history.</p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4" /> {error}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
        <div className="p-5 border-b border-slate-100 flex flex-wrap gap-3 items-center justify-between">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by name, ID, or designation..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-10 pr-4 py-2 bg-slate-50 border border-slate-200 focus:bg-white focus:border-emerald-500 rounded-xl text-sm outline-none w-72"
            />
          </div>

          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="px-4 py-2 bg-white border border-slate-200 rounded-xl text-sm text-slate-700"
          >
            {departments.map((d) => (
              <option key={d} value={d}>{d === 'ALL' ? 'All Departments' : d}</option>
            ))}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead className="bg-slate-50 text-slate-500 uppercase text-xs font-bold tracking-wider border-b border-slate-200">
              <tr>
                <th className="px-6 py-4">Employee</th>
                <th className="px-6 py-4">Code</th>
                <th className="px-6 py-4">Department</th>
                <th className="px-6 py-4">Designation</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={6} className="px-6 py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600" /></td></tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-16 text-center text-slate-400">
                    <Users className="w-10 h-10 mx-auto mb-3 opacity-30" />
                    <p>{companyId ? 'No matching employees found. Process a payroll batch to sync employees.' : 'Set up your Company Profile first.'}</p>
                  </td>
                </tr>
              ) : filtered.map((emp) => (
                <tr key={emp.id} className="hover:bg-slate-50">
                  <td className="px-6 py-4 font-bold text-slate-900">{emp.full_name}</td>
                  <td className="px-6 py-4 font-mono text-xs text-slate-600">{emp.employee_code || '—'}</td>
                  <td className="px-6 py-4 text-slate-600">{emp.department || '—'}</td>
                  <td className="px-6 py-4 text-slate-600">{emp.designation || '—'}</td>
                  <td className="px-6 py-4">
                    <button
                      onClick={() => toggleStatus(emp)}
                      className={`px-2.5 py-1 rounded-full text-[10px] font-bold uppercase ${
                        (emp.status || 'active') === 'active'
                          ? 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {emp.status || 'active'}
                    </button>
                  </td>
                  <td className="px-6 py-4 text-right">
                    <button
                      onClick={() => openEmployeeDetail(emp)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-xs font-bold"
                    >
                      <Eye className="w-3.5 h-3.5" /> View History
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Detail & Slip History Modal */}
      {selectedEmployee && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-hidden flex flex-col">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="font-bold text-slate-900">{selectedEmployee.full_name}</h3>
                <p className="text-xs text-slate-500">{selectedEmployee.employee_code} • {selectedEmployee.designation || '—'}</p>
              </div>
              <button onClick={() => setSelectedEmployee(null)} className="p-1.5 rounded-lg hover:bg-slate-100"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-6 overflow-y-auto space-y-6 text-sm">
              <div className="grid grid-cols-2 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-200 text-xs">
                <div><span className="text-slate-500">Department:</span> <strong>{selectedEmployee.department || '—'}</strong></div>
                <div><span className="text-slate-500">Location:</span> <strong>{selectedEmployee.location || '—'}</strong></div>
                <div><span className="text-slate-500">Bank:</span> <strong>{selectedEmployee.bank_details?.bank_name || '—'}</strong></div>
                <div><span className="text-slate-500">Account No:</span> <strong className="font-mono">{selectedEmployee.bank_details?.account_no || '—'}</strong></div>
                <div><span className="text-slate-500">UAN:</span> <strong className="font-mono">{selectedEmployee.uan || '—'}</strong></div>
                <div><span className="text-slate-500">ESIC No:</span> <strong className="font-mono">{selectedEmployee.esic_no || '—'}</strong></div>
              </div>

              <div>
                <h4 className="font-bold text-slate-900 mb-3">Salary Slip History</h4>
                {slipsLoading ? (
                  <div className="py-10 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600" /></div>
                ) : employeeSlips.length === 0 ? (
                  <p className="text-slate-400 text-xs">No salary slips generated for this employee yet.</p>
                ) : (
                  <div className="border border-slate-200 rounded-xl overflow-hidden">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-50 text-slate-500 uppercase">
                        <tr>
                          <th className="px-4 py-2">Period</th>
                          <th className="px-4 py-2 text-right">Net Pay (₹)</th>
                          <th className="px-4 py-2">Status</th>
                          <th className="px-4 py-2 text-right">PDF</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {employeeSlips.map((s) => (
                          <tr key={s.id}>
                            <td className="px-4 py-2.5 font-medium">{s.period_month} {s.period_year}</td>
                            <td className="px-4 py-2.5 text-right font-mono font-bold">{formatINR(s.net_amount)}</td>
                            <td className="px-4 py-2.5 uppercase">{s.status}</td>
                            <td className="px-4 py-2.5 text-right">
                              {s.storage_path ? (
                                <button onClick={() => downloadSlip(s.id)} className="text-emerald-600 hover:underline inline-flex items-center gap-1 font-bold">
                                  <Download className="w-3.5 h-3.5" /> Download
                                </button>
                              ) : <span className="text-slate-400">Legacy</span>}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default HREmployees
