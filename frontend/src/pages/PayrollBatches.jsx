import React, { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  FileArchive,
  Loader2,
  RefreshCw,
  X,
} from 'lucide-react'
import { payrollApi, extractApiError } from '../lib/api'

function formatINR(val) {
  const num = Number(val || 0)
  return num.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const STATUS_STYLE = {
  uploaded: 'bg-slate-100 text-slate-700',
  validating: 'bg-blue-50 text-blue-700',
  validation_failed: 'bg-red-50 text-red-700',
  ready_for_approval: 'bg-amber-50 text-amber-700',
  approved: 'bg-indigo-50 text-indigo-700',
  processing: 'bg-blue-50 text-blue-700',
  completed: 'bg-emerald-50 text-emerald-700',
  failed: 'bg-red-50 text-red-700',
}

export default function PayrollBatches({ title = 'Payroll Batches' }) {
  const [batches, setBatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await payrollApi.listBatches()
      setBatches(data)
    } catch (err) {
      setError(extractApiError(err, 'Failed to load payroll batches'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const openDetail = async (batchId) => {
    setDetailLoading(true)
    setError(null)
    try {
      const data = await payrollApi.getBatch(batchId)
      setSelected(data)
    } catch (err) {
      setError(extractApiError(err, 'Failed to load batch details'))
    } finally {
      setDetailLoading(false)
    }
  }

  const handleDownloadZip = async (batchId) => {
    try {
      const url = await payrollApi.getBatchZipUrl(batchId)
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setError(extractApiError(err, 'ZIP download unavailable'))
    }
  }

  const handleDownloadCombinedPdf = async (batchId) => {
    try {
      const url = await payrollApi.getBatchCombinedPdfUrl(batchId)
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setError(extractApiError(err, 'Combined PDF download unavailable'))
    }
  }

  const handleDownloadSlip = async (slipId) => {
    try {
      const url = await payrollApi.getSlipDownloadUrl(slipId)
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      setError(extractApiError(err, 'PDF download unavailable'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
          <p className="text-sm text-slate-500 mt-1">Track uploaded payroll batches, approvals, reconciliation status, and archives.</p>
        </div>
        <button
          onClick={load}
          className="px-4 py-2 rounded-xl border border-slate-200 bg-white text-sm font-bold text-slate-700 hover:bg-slate-50 flex items-center gap-2"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4" /> {error}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-5 py-3.5">Company</th>
                <th className="px-5 py-3.5">Period</th>
                <th className="px-5 py-3.5">File</th>
                <th className="px-5 py-3.5 text-right">Employees</th>
                <th className="px-5 py-3.5 text-right">Net Total (₹)</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={7} className="px-5 py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600" /></td></tr>
              ) : batches.length === 0 ? (
                <tr><td colSpan={7} className="px-5 py-16 text-center text-slate-400">No payroll batches uploaded yet.</td></tr>
              ) : batches.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50">
                  <td className="px-5 py-3.5 font-semibold text-slate-900">{b.companies?.name || '—'}</td>
                  <td className="px-5 py-3.5">{b.period_month} {b.period_year}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-500 font-mono truncate max-w-[180px]">{b.original_filename}</td>
                  <td className="px-5 py-3.5 text-right font-mono">{b.total_employees}</td>
                  <td className="px-5 py-3.5 text-right font-mono font-bold text-slate-900">{formatINR(b.total_net)}</td>
                  <td className="px-5 py-3.5">
                    <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold uppercase ${STATUS_STYLE[b.status] || STATUS_STYLE.uploaded}`}>
                      {String(b.status || '').replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    <div className="inline-flex gap-2">
                      <button
                        onClick={() => openDetail(b.id)}
                        className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                        title="View batch details"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                      {b.reconciliation_summary?.combined_pdf_storage_path && (
                        <button
                          onClick={() => handleDownloadCombinedPdf(b.id)}
                          className="p-2 rounded-lg text-slate-700 hover:bg-slate-100"
                          title="Download combined PDF"
                        >
                          <Download className="w-4 h-4" />
                        </button>
                      )}
                      {b.zip_storage_path && (
                        <button
                          onClick={() => handleDownloadZip(b.id)}
                          className="p-2 rounded-lg text-emerald-600 hover:bg-emerald-50"
                          title="Download bulk ZIP"
                        >
                          <FileArchive className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Batch Detail Modal */}
      {(selected || detailLoading) && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[90vh] overflow-hidden flex flex-col">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-bold text-slate-900">
                {selected ? `${selected.company?.name} — ${selected.batch.period_month} ${selected.batch.period_year}` : 'Loading batch...'}
              </h3>
              <button onClick={() => setSelected(null)} className="p-1.5 rounded-lg hover:bg-slate-100"><X className="w-5 h-5" /></button>
            </div>
            {detailLoading ? (
              <div className="p-16 text-center"><Loader2 className="w-8 h-8 animate-spin mx-auto text-emerald-600" /></div>
            ) : selected && (
              <div className="p-6 overflow-y-auto space-y-6 text-sm">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 bg-slate-50 p-4 rounded-xl border border-slate-200">
                  <div><p className="text-xs text-slate-500">Status</p><p className="font-bold uppercase text-xs mt-1">{selected.batch.status?.replace(/_/g, ' ')}</p></div>
                  <div><p className="text-xs text-slate-500">PDFs Generated</p><p className="font-bold mt-1">{selected.batch.generated_pdf_count} / {selected.batch.total_employees}</p></div>
                  <div><p className="text-xs text-slate-500">Net Payroll</p><p className="font-bold text-emerald-700 mt-1">₹ {formatINR(selected.batch.total_net)}</p></div>
                  <div>
                    <p className="text-xs text-slate-500">Reconciled</p>
                    <p className="font-bold mt-1 flex items-center gap-1">
                      {selected.batch.reconciliation_summary?.passed
                        ? <><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Passed</>
                        : <><AlertCircle className="w-4 h-4 text-amber-600" /> Pending / Failed</>}
                    </p>
                  </div>
                </div>

                {/* Generated slips */}
                {selected.slips?.length > 0 && (
                  <div>
                    <h4 className="font-bold text-slate-900 mb-2">Generated Salary Slips ({selected.slips.length})</h4>
                    <div className="border border-slate-200 rounded-xl overflow-hidden max-h-60 overflow-y-auto">
                      <table className="w-full text-xs text-left">
                        <thead className="bg-slate-50 text-slate-500 uppercase sticky top-0">
                          <tr>
                            <th className="px-4 py-2">Slip ID</th>
                            <th className="px-4 py-2 text-right">Net (₹)</th>
                            <th className="px-4 py-2">Reconciled</th>
                            <th className="px-4 py-2 text-right">Download</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {selected.slips.map((s) => (
                            <tr key={s.id}>
                              <td className="px-4 py-2 font-mono">{s.id.slice(0, 8)}…</td>
                              <td className="px-4 py-2 text-right font-mono font-bold">{formatINR(s.net_amount)}</td>
                              <td className="px-4 py-2">{s.reconciled ? 'Yes' : 'No'}</td>
                              <td className="px-4 py-2 text-right">
                                {s.storage_path ? (
                                  <button onClick={() => handleDownloadSlip(s.id)} className="text-emerald-600 hover:underline inline-flex items-center gap-1 font-bold">
                                    <Download className="w-3.5 h-3.5" /> PDF
                                  </button>
                                ) : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Audit trail */}
                {selected.audit_logs?.length > 0 && (
                  <div>
                    <h4 className="font-bold text-slate-900 mb-2">Audit Trail</h4>
                    <div className="space-y-2">
                      {selected.audit_logs.map((log) => (
                        <div key={log.id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 flex justify-between text-xs">
                          <span className="font-mono font-semibold text-slate-700">{log.action}</span>
                          <span className="text-slate-500">{new Date(log.created_at).toLocaleString()}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
