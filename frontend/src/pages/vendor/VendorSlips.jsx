import React, { useState, useEffect } from 'react'
import { FileText, Download, Calendar, User, IndianRupee, Search, Filter, Building2, ChevronRight } from 'lucide-react'
import { supabase } from '../../lib/supabase'
import { payrollApi, extractApiError } from '../../lib/api'
import { motion, AnimatePresence } from 'framer-motion'

const VendorSlips = ({ profile }) => {
  const [companies, setCompanies] = useState([])
  const [selectedCompanyId, setSelectedCompanyId] = useState(null)
  const [slips, setSlips] = useState([])
  const [loading, setLoading] = useState(true)
  const [slipsLoading, setSlipsLoading] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  useEffect(() => {
    fetchCompanies()
  }, [])

  useEffect(() => {
    if (selectedCompanyId) {
      fetchSlips(selectedCompanyId)
    }
  }, [selectedCompanyId])

  const fetchCompanies = async () => {
    try {
      // Get all companies linked to this vendor
      const { data: vcData, error: vcError } = await supabase
        .from('vendor_companies')
        .select('company_id')
        .eq('vendor_id', profile.id)

      if (vcError) throw vcError

      if (vcData && vcData.length > 0) {
        const companyIds = vcData.map(vc => vc.company_id)
        const { data: companyData, error: companyError } = await supabase
          .from('companies')
          .select('id, name, logo_url')
          .in('id', companyIds)

        if (companyError) throw companyError
        setCompanies(companyData || [])

        // Auto-select first company
        if (companyData && companyData.length > 0) {
          setSelectedCompanyId(companyData[0].id)
        }
      }
    } catch (err) {
      console.error('Error fetching companies:', err)
    } finally {
      setLoading(false)
    }
  }

  const fetchSlips = async (companyId) => {
    setSlipsLoading(true)
    try {
      const { data, error } = await supabase
        .from('salary_slips')
        .select(`
          *,
          employees (
            full_name,
            employee_code
          )
        `)
        .eq('company_id', companyId)
        .eq('generated_by', profile.id)
        .order('created_at', { ascending: false })

      if (error) throw error
      setSlips(data || [])
    } catch (err) {
      console.error('Error fetching slips:', err)
    } finally {
      setSlipsLoading(false)
    }
  }

  const handleDownloadSlip = async (slip) => {
    try {
      if (slip.storage_path) {
        const signedUrl = await payrollApi.getSlipDownloadUrl(slip.id)
        window.open(signedUrl, '_blank', 'noopener,noreferrer')
        return
      }
      if (slip.pdf_url) {
        window.open(slip.pdf_url, '_blank', 'noopener,noreferrer')
        return
      }
      alert('PDF file is not stored in private storage for this legacy slip.')
    } catch (err) {
      alert(extractApiError(err, 'Failed to download PDF slip'))
    }
  }

  const filteredSlips = slips.filter(slip => {
    const term = searchTerm.toLowerCase()
    return (
      slip.employees?.full_name?.toLowerCase().includes(term) ||
      slip.employees?.employee_code?.toLowerCase().includes(term) ||
      slip.period_month?.toLowerCase().includes(term)
    )
  })

  const selectedCompany = companies.find(c => c.id === selectedCompanyId)

  if (loading) {
    return (
      <div className="glass p-20 flex flex-col items-center justify-center space-y-4 rounded-3xl">
        <div className="w-12 h-12 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
        <p className="text-slate-500 font-medium italic">Loading companies...</p>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Salary Slips</h1>
          <p className="text-slate-500 mt-1">View and download generated salary slips across all your clients.</p>
        </div>

        {/* Search Bar */}
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search by employee name, ID, or month..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-white shadow-sm focus:ring-2 focus:ring-emerald-500 transition-all outline-none w-80 text-sm"
            />
          </div>
        </div>
      </div>

      {/* Company Tabs */}
      {companies.length > 0 ? (
        <div className="flex gap-2 overflow-x-auto pb-2">
          {companies.map(company => (
            <button
              key={company.id}
              onClick={() => setSelectedCompanyId(company.id)}
              className={`
                flex items-center gap-2 px-5 py-2.5 rounded-xl font-medium text-sm transition-all whitespace-nowrap
                ${selectedCompanyId === company.id
                  ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-600/20'
                  : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50 hover:border-emerald-300'}
              `}
            >
              <Building2 className="w-4 h-4" />
              {company.name}
            </button>
          ))}
        </div>
      ) : (
        <div className="glass p-12 text-center text-slate-400 rounded-3xl border border-slate-200">
          <Building2 className="w-12 h-12 mx-auto mb-4 opacity-20" />
          <h3 className="text-lg font-bold text-slate-900 mb-2">No Clients Found</h3>
          <p className="max-w-xs mx-auto text-sm">Add a client company first from the "My Clients" page to start viewing salary slips.</p>
        </div>
      )}

      {/* Slips Table */}
      {selectedCompanyId && (
        <>
          {/* Active Company Header */}
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Building2 className="w-4 h-4" />
            <span>Showing slips for</span>
            <span className="font-bold text-slate-900">{selectedCompany?.name}</span>
            <ChevronRight className="w-3 h-3" />
            <span className="text-emerald-600 font-bold">{filteredSlips.length} slip{filteredSlips.length !== 1 ? 's' : ''}</span>
          </div>

          {slipsLoading ? (
            <div className="glass p-16 flex flex-col items-center justify-center space-y-4 rounded-3xl">
              <div className="w-10 h-10 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
              <p className="text-slate-500 font-medium italic text-sm">Loading slips...</p>
            </div>
          ) : filteredSlips.length > 0 ? (
            <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200">
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Employee</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Employee ID</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Month / Year</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Net Amount</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Generated</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider">Status</th>
                    <th className="px-6 py-4 text-xs font-bold text-slate-500 uppercase tracking-wider text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {filteredSlips.map((slip, i) => (
                    <motion.tr
                      key={slip.id}
                      initial={{ opacity: 0, x: -10 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: i * 0.03 }}
                      className="hover:bg-slate-50 transition-all group"
                    >
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-600 flex items-center justify-center font-bold text-xs">
                            {slip.employees?.full_name?.charAt(0) || '?'}
                          </div>
                          <p className="font-bold text-slate-900">{slip.employees?.full_name || 'Unknown'}</p>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <span className="font-mono text-xs bg-slate-100 text-slate-600 px-2 py-1 rounded-lg">
                          {slip.employees?.employee_code || '—'}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2 text-slate-600 font-medium">
                          <Calendar className="w-4 h-4 text-slate-400" />
                          {slip.period_month} {slip.period_year}
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-1 text-slate-900 font-bold">
                          <IndianRupee className="w-3 h-3" />
                          {slip.net_amount?.toLocaleString() || '0'}
                        </div>
                      </td>
                      <td className="px-6 py-4 text-slate-500">
                        {new Date(slip.created_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })}
                      </td>
                      <td className="px-6 py-4">
                        <span className={`px-3 py-1 rounded-full text-xs font-bold ${
                          slip.status === 'generated'
                            ? 'bg-emerald-50 text-emerald-600'
                            : 'bg-amber-50 text-amber-600'
                        }`}>
                          {slip.status?.toUpperCase()}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          onClick={() => handleDownloadSlip(slip)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold bg-emerald-50 text-emerald-600 hover:bg-emerald-100 transition-all opacity-0 group-hover:opacity-100"
                          title={`Download slip for ${slip.employees?.employee_code}`}
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download
                        </button>
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="glass p-16 text-center text-slate-400 rounded-3xl border border-slate-200">
              <FileText className="w-14 h-14 mx-auto mb-4 opacity-10" />
              <h3 className="text-lg font-bold text-slate-900 mb-2">No Slips Found</h3>
              <p className="max-w-xs mx-auto text-sm">
                {searchTerm
                  ? `No slips matching "${searchTerm}" for this company.`
                  : 'No salary slips have been generated for this company yet. Use the Bulk Upload page to get started.'}
              </p>
            </div>
          )}
        </>
      )}
    </div>
  )
}

export default VendorSlips
