import React, { useState, useCallback, useEffect, useMemo } from 'react'
import { useDropzone } from 'react-dropzone'
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Building2,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  Eye,
  FileArchive,
  FileCheck,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { payrollApi, extractApiError } from '../lib/api'

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

function formatINR(val) {
  const num = Number(val || 0)
  if (Number.isNaN(num)) return '0.00'
  return num.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function StatusBadge({ status }) {
  const styles = {
    exact: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    alias: 'bg-blue-50 text-blue-700 border-blue-200',
    template: 'bg-purple-50 text-purple-700 border-purple-200',
    manual: 'bg-slate-900 text-white border-slate-900',
    ambiguous: 'bg-amber-50 text-amber-700 border-amber-200',
    unmapped: 'bg-slate-100 text-slate-500 border-slate-200',
    valid: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    warning: 'bg-amber-50 text-amber-700 border-amber-200',
    error: 'bg-red-50 text-red-700 border-red-200',
    ERROR: 'bg-red-50 text-red-700 border-red-200',
    WARNING: 'bg-amber-50 text-amber-700 border-amber-200',
    INFO: 'bg-blue-50 text-blue-700 border-blue-200',
  }
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${styles[status] || styles.unmapped}`}>
      {status}
    </span>
  )
}

export default function PayrollWizard({
  companies = [],
  initialCompanyId = '',
  title = 'Generate Salary Slips',
  subtitle = 'Upload Excel → automatic detection & validation → generate dynamic payslips in one click.',
  onViewBatches,
}) {
  const now = new Date()
  // Simplified 3-stage flow: 'upload' -> 'review' -> 'results'
  const [stage, setStage] = useState('upload')
  const [companyId, setCompanyId] = useState(initialCompanyId || companies[0]?.id || '')
  const [periodMonth, setPeriodMonth] = useState(MONTHS[now.getMonth()])
  const [periodYear, setPeriodYear] = useState(now.getFullYear())

  const [file, setFile] = useState(null)
  const [batchResult, setBatchResult] = useState(null)
  const [mapping, setMapping] = useState({})
  const [selectedSheet, setSelectedSheet] = useState('')
  const [showMapping, setShowMapping] = useState(false)
  const [showIssues, setShowIssues] = useState(false)
  const [warningsAccepted, setWarningsAccepted] = useState(false)

  const [inspectRow, setInspectRow] = useState(null)
  const [rowOverrides, setRowOverrides] = useState({})
  const [searchTerm, setSearchTerm] = useState('')
  const [generationResult, setGenerationResult] = useState(null)

  const [busy, setBusy] = useState(false)
  const [busyLabel, setBusyLabel] = useState('')
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    if (!companyId && companies.length > 0) {
      setCompanyId(initialCompanyId || companies[0].id)
    }
  }, [companies, companyId, initialCompanyId])

  const selectedCompany = useMemo(
    () => companies.find((c) => c.id === companyId),
    [companies, companyId],
  )

  const runSmartUpload = async (uploadFile, overrideSheet = '') => {
    if (!uploadFile || !companyId) return
    setBusy(true)
    setBusyLabel('Reading Excel, detecting columns & validating employee records...')
    setError(null)
    try {
      const fd = new FormData()
      fd.append('file', uploadFile)
      fd.append('company_id', companyId)
      fd.append('period_month', periodMonth)
      fd.append('period_year', String(periodYear))
      if (overrideSheet) fd.append('sheet_name', overrideSheet)
      fd.append(
        'idempotency_key',
        `${companyId}-${periodYear}-${periodMonth}-${uploadFile.name}-${uploadFile.size}-${Date.now()}`,
      )

      const data = await payrollApi.smartUpload(fd)
      setBatchResult(data)
      setMapping(data.mapping?.mapping || {})
      setSelectedSheet(data.batch?.sheet_name || '')
      setWarningsAccepted(false)
      setRowOverrides({})

      // Only expand manual mapping if confidence is low / required fields missing / ambiguous
      const needsMappingReview =
        !data.validation_report?.auto_mapping_confident ||
        (data.mapping?.missing_required_fields?.length || 0) > 0 ||
        (data.mapping?.ambiguous_fields?.length || 0) > 0
      setShowMapping(needsMappingReview)

      const hasProblems =
        (data.validation_report?.error_count || 0) > 0 ||
        (data.validation_report?.warning_count || 0) > 0
      setShowIssues(hasProblems)
      setStage('review')
    } catch (err) {
      setError(extractApiError(err, 'Failed to process Excel file'))
    } finally {
      setBusy(false)
      setBusyLabel('')
    }
  }

  const onDrop = useCallback(
    (accepted) => {
      const f = accepted[0]
      if (!f) return
      const lower = f.name.toLowerCase()
      if (lower.endsWith('.xlsx') || lower.endsWith('.xls') || lower.endsWith('.csv')) {
        setFile(f)
        setError(null)
        if (companyId) {
          runSmartUpload(f)
        }
      } else {
        setError('Unsupported file format. Please upload .xlsx, .xls, or .csv.')
      }
    },
    [companyId, periodMonth, periodYear],
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
      'text/csv': ['.csv'],
    },
  })

  const runRevalidate = async (nextMapping = mapping, nextOverrides = rowOverrides) => {
    if (!batchResult?.batch?.id) return
    setBusy(true)
    setBusyLabel('Revalidating payroll data...')
    setError(null)
    try {
      const data = await payrollApi.revalidateBatch(batchResult.batch.id, nextMapping, nextOverrides)
      setBatchResult((prev) => ({ ...prev, ...data }))
      setMapping(data.mapping?.mapping || nextMapping)
      setWarningsAccepted(false)
      setNotice('Payroll revalidated successfully.')
      setTimeout(() => setNotice(null), 3000)
    } catch (err) {
      setError(extractApiError(err, 'Revalidation failed'))
    } finally {
      setBusy(false)
      setBusyLabel('')
    }
  }

  const handleGenerateOneClick = async () => {
    if (!batchResult?.batch?.id) return
    const report = batchResult.validation_report
    const warningCodes = [
      ...new Set((report?.issues || []).filter((i) => i.severity === 'WARNING').map((i) => i.code)),
    ]

    setBusy(true)
    setError(null)
    try {
      setBusyLabel('Approving batch & saving company mapping template...')
      await payrollApi.approveBatch(
        batchResult.batch.id,
        warningCodes.length > 0 ? warningCodes : [],
        true,
      )
      setBusyLabel('Generating dynamic A4 payslips, combined PDF, ZIP & reconciling...')
      const gen = await payrollApi.generateBatch(batchResult.batch.id)
      setGenerationResult(gen)
      setStage('results')
    } catch (err) {
      setError(extractApiError(err, 'Failed to generate salary slips'))
    } finally {
      setBusy(false)
      setBusyLabel('')
    }
  }

  const resetAll = () => {
    setStage('upload')
    setFile(null)
    setBatchResult(null)
    setGenerationResult(null)
    setRowOverrides({})
    setWarningsAccepted(false)
    setShowMapping(false)
    setShowIssues(false)
    setError(null)
    setNotice(null)
  }

  const report = batchResult?.validation_report
  const records = report?.records || []
  const filteredRecords = useMemo(() => {
    const q = searchTerm.toLowerCase().trim()
    if (!q) return records
    return records.filter(
      (r) =>
        (r.employee_name || '').toLowerCase().includes(q) ||
        (r.employee_code || '').toLowerCase().includes(q),
    )
  }, [records, searchTerm])

  const mappingEntries = batchResult?.mapping?.entries || []
  const headers = batchResult?.headers || []
  const sheets = batchResult?.sheets || []
  const recon = generationResult?.reconciliation
  const individualSlips = generationResult?.individual_slips || []

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
          <p className="text-slate-500 mt-1 text-sm">{subtitle}</p>
        </div>
        <div className="flex items-center gap-3">
          {onViewBatches && (
            <button
              type="button"
              onClick={onViewBatches}
              className="px-4 py-2 rounded-xl border border-slate-200 bg-white text-sm font-bold text-slate-700 hover:bg-slate-50"
            >
              Batch History
            </button>
          )}
          <button
            type="button"
            onClick={() => payrollApi.downloadTemplate().catch((e) => setError(extractApiError(e)))}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 text-sm font-bold hover:bg-emerald-100"
          >
            <Download className="w-4 h-4" />
            Excel Template
          </button>
        </div>
      </div>

      {/* Compact 3-stage pill indicator */}
      <div className="flex items-center gap-2 text-xs font-bold">
        {[
          { id: 'upload', label: '1. Upload Excel' },
          { id: 'review', label: '2. Quick Review & Generate' },
          { id: 'results', label: '3. Download Payslips' },
        ].map((item, idx) => {
          const active = stage === item.id
          const done = (stage === 'review' && idx === 0) || (stage === 'results' && idx < 2)
          return (
            <React.Fragment key={item.id}>
              <span
                className={`px-3 py-1.5 rounded-full ${
                  active
                    ? 'bg-emerald-600 text-white'
                    : done
                    ? 'bg-emerald-100 text-emerald-700'
                    : 'bg-slate-100 text-slate-400'
                }`}
              >
                {done ? '✓ ' : ''}{item.label}
              </span>
              {idx < 2 && <span className="text-slate-300">→</span>}
            </React.Fragment>
          )
        })}
      </div>

      {/* Alerts */}
      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <div className="flex-1 text-sm font-medium">{error}</div>
          <button onClick={() => setError(null)} className="text-red-400 hover:text-red-700"><X className="w-4 h-4" /></button>
        </div>
      )}
      {notice && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center gap-2 text-sm font-medium">
          <CheckCircle2 className="w-4 h-4" />
          {notice}
        </div>
      )}
      {busy && (
        <div className="p-4 rounded-xl bg-slate-900 text-white flex items-center gap-3 text-sm font-medium">
          <Loader2 className="w-5 h-5 animate-spin text-emerald-400" />
          {busyLabel || 'Processing...'}
        </div>
      )}

      {/* STAGE 1: One-Click Upload */}
      {stage === 'upload' && (
        <div className="bg-white border border-slate-200 rounded-2xl p-8 space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="space-y-1.5">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Building2 className="w-3.5 h-3.5" /> Company
              </label>
              <select
                value={companyId}
                onChange={(e) => setCompanyId(e.target.value)}
                className="input-field bg-white"
              >
                <option value="" disabled>Select company...</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5" /> Month
              </label>
              <select value={periodMonth} onChange={(e) => setPeriodMonth(e.target.value)} className="input-field bg-white">
                {MONTHS.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Year</label>
              <input
                type="number"
                min={2000}
                max={2100}
                value={periodYear}
                onChange={(e) => setPeriodYear(Number(e.target.value))}
                className="input-field bg-white"
              />
            </div>
          </div>

          <div
            {...getRootProps()}
            className={`p-14 rounded-2xl border-2 border-dashed text-center cursor-pointer transition-all ${
              isDragActive
                ? 'border-emerald-500 bg-emerald-50'
                : 'border-slate-300 hover:border-emerald-500 hover:bg-emerald-50/20'
            } ${!companyId ? 'opacity-50 pointer-events-none' : ''}`}
          >
            <input {...getInputProps()} />
            <div className="w-16 h-16 rounded-2xl mx-auto mb-4 bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Upload className="w-8 h-8" />
            </div>
            <p className="font-bold text-slate-900 text-lg">
              {isDragActive ? 'Drop Excel file to auto-process' : 'Drop your payroll Excel or CSV here'}
            </p>
            <p className="text-sm text-slate-500 mt-1">
              Supports .xlsx, .xls & .csv — SlipStack automatically detects columns, skips NA optional components, and prepares dynamic payslips.
            </p>
            <div className="mt-4 inline-flex items-center gap-1.5 text-xs font-bold text-emerald-700 bg-emerald-50 px-3 py-1.5 rounded-full">
              <Sparkles className="w-3.5 h-3.5" /> Auto-processing starts instantly on upload
            </div>
          </div>

          {companies.length === 0 && (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 text-sm">
              No company profile found. Create or link a company first before uploading payroll.
            </div>
          )}
        </div>
      )}

      {/* STAGE 2: Auto Summary, Quick Preview & One-Click Generate */}
      {stage === 'review' && report && (
        <div className="space-y-5">
          {/* Summary header bar */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold text-slate-900">
                  {selectedCompany?.name} — {periodMonth} {periodYear}
                </h2>
                <span className="text-xs font-mono bg-slate-100 text-slate-600 px-2 py-0.5 rounded">
                  {batchResult?.batch?.original_filename}
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Detected {report.detected_earning_columns?.length || 0} earning & {report.detected_deduction_columns?.length || 0} deduction column(s)
                {report.not_applicable_count > 0 ? ` • ${report.not_applicable_count} optional/NA component cell(s) skipped per employee` : ''}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {sheets.length > 1 && (
                <select
                  value={selectedSheet}
                  onChange={(e) => {
                    setSelectedSheet(e.target.value)
                    if (file) runSmartUpload(file, e.target.value)
                  }}
                  className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold"
                >
                  {sheets.map((s) => <option key={s} value={s}>Sheet: {s}</option>)}
                </select>
              )}
              <button
                type="button"
                onClick={() => setShowMapping((v) => !v)}
                className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 hover:bg-slate-50 flex items-center gap-1.5"
              >
                <SlidersHorizontal className="w-3.5 h-3.5" />
                {showMapping ? 'Hide Mapping' : 'Adjust Mapping'}
              </button>
              <button
                type="button"
                onClick={resetAll}
                className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-600 hover:bg-slate-50 flex items-center gap-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" /> Upload Another
              </button>
            </div>
          </div>

          {/* KPI Strip */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-slate-500">Employees</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{report.total_employees}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-slate-500">Valid</p>
              <p className="text-2xl font-bold text-emerald-600 mt-1">{report.valid_employees}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-slate-500">Warnings</p>
              <p className="text-2xl font-bold text-amber-600 mt-1">{report.warning_count}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-slate-500">Blocking Errors</p>
              <p className="text-2xl font-bold text-red-600 mt-1">{report.error_count}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-slate-500">Optional / NA Skipped</p>
              <p className="text-2xl font-bold text-blue-600 mt-1">{report.not_applicable_count || 0}</p>
            </div>
            <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-4">
              <p className="text-[10px] font-bold uppercase text-emerald-700">Total Net Pay</p>
              <p className="text-xl font-bold text-emerald-700 mt-1">₹ {formatINR(report.total_net)}</p>
            </div>
          </div>

          {/* Detected Components Chips */}
          {((report.detected_earning_columns?.length || 0) > 0 ||
            (report.detected_deduction_columns?.length || 0) > 0 ||
            (report.excluded_employer_columns?.length || 0) > 0 ||
            (report.unknown_review_columns?.length || 0) > 0) && (
            <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-wrap gap-2 items-center text-xs">
              <span className="font-bold text-slate-500 mr-1">Columns:</span>
              {(report.detected_earning_columns || []).map((c) => (
                <span key={`e-${c}`} className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                  + {c}
                </span>
              ))}
              {(report.detected_deduction_columns || []).map((c) => (
                <span key={`d-${c}`} className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200 font-medium">
                  − {c}
                </span>
              ))}
              {(report.excluded_employer_columns || []).map((c) => (
                <span key={`er-${c}`} className="px-2.5 py-1 rounded-full bg-purple-50 text-purple-700 border border-purple-200 font-medium" title="Employer contribution excluded from employee payslip & calculations">
                  ✕ {c} (Employer — excluded)
                </span>
              ))}
              {(report.unknown_review_columns || []).map((c) => (
                <span key={`u-${c}`} className="px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 border border-amber-200 font-medium" title="Unrecognized column excluded until reviewed">
                  ? {c} (Needs review — excluded)
                </span>
              ))}
            </div>
          )}

          {/* Collapsible Column Mapping (auto-expanded only when uncertain) */}
          {showMapping && (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-slate-900 text-sm">Column Mapping Override</h3>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => runRevalidate(mapping, rowOverrides)}
                  className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Apply & Revalidate
                </button>
              </div>
              {!report.auto_mapping_confident && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  Some columns were ambiguous or missing. Please verify and click <strong>Apply & Revalidate</strong>.
                </div>
              )}
              <div className="overflow-x-auto max-h-80 overflow-y-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 uppercase text-slate-500 sticky top-0 border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-2.5">Field</th>
                      <th className="px-4 py-2.5">Status</th>
                      <th className="px-4 py-2.5">Excel Column</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {mappingEntries.map((entry) => (
                      <tr key={entry.field}>
                        <td className="px-4 py-2 font-medium text-slate-900">
                          {entry.label} {entry.required && <span className="text-red-500">*</span>}
                        </td>
                        <td className="px-4 py-2"><StatusBadge status={entry.status} /></td>
                        <td className="px-4 py-2">
                          <select
                            value={mapping[entry.field] || ''}
                            onChange={(e) => setMapping((prev) => ({ ...prev, [entry.field]: e.target.value || null }))}
                            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs w-60"
                          >
                            <option value="">— Not mapped —</option>
                            {headers.map((h) => <option key={h} value={h}>{h}</option>)}
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Collapsible Validation Issues */}
          {report.issues?.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <button
                type="button"
                onClick={() => setShowIssues((v) => !v)}
                className="w-full px-6 py-3.5 flex items-center justify-between text-sm font-bold text-slate-900 hover:bg-slate-50"
              >
                <span>Validation Messages ({report.issues.length})</span>
                {showIssues ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
              {showIssues && (
                <div className="border-t border-slate-200 overflow-x-auto max-h-72 overflow-y-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-500 uppercase sticky top-0">
                      <tr>
                        <th className="px-4 py-2">Level</th>
                        <th className="px-4 py-2">Row</th>
                        <th className="px-4 py-2">Column</th>
                        <th className="px-4 py-2">Message</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {report.issues.map((i, idx) => (
                        <tr key={idx}>
                          <td className="px-4 py-2"><StatusBadge status={i.severity} /></td>
                          <td className="px-4 py-2 font-mono">{i.row_number || '—'}</td>
                          <td className="px-4 py-2 font-mono">{i.column || '—'}</td>
                          <td className="px-4 py-2 text-slate-700">{i.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Employee Preview Table showing dynamic per-employee components */}
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
              <h3 className="font-bold text-slate-900 text-sm">
                Employee Preview ({filteredRecords.length})
              </h3>
              <input
                type="text"
                placeholder="Search employee..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="input-field bg-white max-w-xs text-xs py-1.5"
              />
            </div>
            <div className="overflow-x-auto max-h-96 overflow-y-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 sticky top-0 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">Emp ID</th>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Active Components</th>
                    <th className="px-4 py-3 text-right">Gross (₹)</th>
                    <th className="px-4 py-3 text-right">Deductions (₹)</th>
                    <th className="px-4 py-3 text-right">Net Pay (₹)</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">View</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredRecords.map((r) => {
                    const activeEarnings = Object.keys(r.calculation?.earnings || {})
                    return (
                      <tr key={r.excel_row_number} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-mono text-xs">{r.employee_code || '—'}</td>
                        <td className="px-4 py-2.5 font-medium text-slate-900">{r.employee_name || '—'}</td>
                        <td className="px-4 py-2.5">
                          <div className="flex flex-wrap gap-1 max-w-xs">
                            {activeEarnings.map((comp) => (
                              <span key={comp} className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-semibold capitalize">
                                {comp.replace(/_/g, ' ')}
                              </span>
                            ))}
                            {(r.calculation?.not_applicable_components?.length || 0) > 0 && (
                              <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 text-[10px]">
                                {r.calculation.not_applicable_components.length} NA
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-xs">{formatINR(r.calculation.effective_gross)}</td>
                        <td className="px-4 py-2.5 text-right font-mono text-xs">{formatINR(r.calculation.effective_deductions)}</td>
                        <td className="px-4 py-2.5 text-right font-mono text-xs font-bold text-emerald-700">{formatINR(r.calculation.effective_net)}</td>
                        <td className="px-4 py-2.5"><StatusBadge status={r.status} /></td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => setInspectRow(r)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-emerald-700 hover:bg-emerald-50"
                          >
                            <Eye className="w-4 h-4" />
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Primary One-Click Action Bar */}
          <div className="bg-slate-900 text-white rounded-2xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-2">
              {!report.can_approve ? (
                <p className="text-red-300 text-sm font-bold">
                  Generation blocked: {report.error_count} error(s) must be fixed first.
                </p>
              ) : report.requires_warning_ack ? (
                <label className="flex items-start gap-2.5 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={warningsAccepted}
                    onChange={(e) => setWarningsAccepted(e.target.checked)}
                    className="mt-1 w-4 h-4 accent-emerald-500"
                  />
                  <span>
                    I reviewed the <strong>{report.warning_count}</strong> warning(s) and confirm generating payslips for <strong>{report.total_employees}</strong> employee(s).
                  </span>
                </label>
              ) : (
                <p className="text-emerald-300 text-sm font-semibold">
                  Ready to generate {report.total_employees} dynamic A4 payslip(s) totaling ₹ {formatINR(report.total_net)}.
                </p>
              )}
            </div>

            <button
              type="button"
              disabled={busy || !report.can_approve || (report.requires_warning_ack && !warningsAccepted)}
              onClick={handleGenerateOneClick}
              className="px-8 py-3.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 transition-all disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
            >
              <FileCheck className="w-5 h-5" />
              Generate Salary Slips
            </button>
          </div>
        </div>
      )}

      {/* STAGE 3: Results (Individual PDFs, Combined PDF, ZIP, Reconciliation) */}
      {stage === 'results' && recon && (
        <div className="space-y-6">
          <div className={`p-7 rounded-2xl border ${recon.passed ? 'bg-emerald-50 border-emerald-200' : 'bg-red-50 border-red-200'} flex flex-col md:flex-row items-center justify-between gap-6`}>
            <div className="flex items-center gap-4">
              <div className={`w-14 h-14 rounded-2xl flex items-center justify-center ${recon.passed ? 'bg-emerald-600 text-white' : 'bg-red-600 text-white'}`}>
                {recon.passed ? <CheckCircle2 className="w-8 h-8" /> : <AlertCircle className="w-8 h-8" />}
              </div>
              <div>
                <h2 className="text-2xl font-bold text-slate-900">
                  {recon.passed ? 'All Salary Slips Generated!' : 'Generation Completed with Issues'}
                </h2>
                <p className="text-sm text-slate-600 mt-1">
                  {recon.generated_pdf_count} of {recon.excel_employee_count} PDFs generated, validated & stored securely.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-3">
              {generationResult?.combined_pdf_download_url && (
                <a
                  href={generationResult.combined_pdf_download_url}
                  target="_blank"
                  rel="noreferrer"
                  className="px-4 py-2.5 rounded-xl bg-slate-900 text-white text-sm font-bold hover:bg-slate-800 flex items-center gap-2"
                >
                  <FileSpreadsheet className="w-4 h-4" /> Combined PDF
                </a>
              )}
              {generationResult?.zip_download_url && (
                <a
                  href={generationResult.zip_download_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn-primary flex items-center gap-2"
                >
                  <FileArchive className="w-4 h-4" /> Download ZIP
                </a>
              )}
              <button
                type="button"
                onClick={resetAll}
                className="px-4 py-2.5 rounded-xl border border-slate-300 bg-white text-sm font-bold text-slate-700 hover:bg-slate-50"
              >
                New Upload
              </button>
            </div>
          </div>

          {/* Individual PDF downloads */}
          {individualSlips.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900 text-sm">
                Individual Payslip Downloads ({individualSlips.length})
              </div>
              <div className="overflow-x-auto max-h-80 overflow-y-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200 sticky top-0">
                    <tr>
                      <th className="px-5 py-3">Emp ID</th>
                      <th className="px-5 py-3">Employee</th>
                      <th className="px-5 py-3">Included Earnings</th>
                      <th className="px-5 py-3 text-right">Net Pay (₹)</th>
                      <th className="px-5 py-3 text-right">PDF</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {individualSlips.map((s) => (
                      <tr key={s.slip_id}>
                        <td className="px-5 py-3 font-mono text-xs">{s.employee_code}</td>
                        <td className="px-5 py-3 font-medium text-slate-900">{s.employee_name}</td>
                        <td className="px-5 py-3">
                          <div className="flex flex-wrap gap-1">
                            {(s.components || []).map((c) => (
                              <span key={c} className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] capitalize">
                                {c.replace(/_/g, ' ')}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="px-5 py-3 text-right font-mono font-bold text-emerald-700">{formatINR(s.net_amount)}</td>
                        <td className="px-5 py-3 text-right">
                          {s.download_url ? (
                            <a
                              href={s.download_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-xs font-bold"
                            >
                              <Download className="w-3.5 h-3.5" /> PDF
                            </a>
                          ) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Reconciliation summary */}
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 font-bold text-slate-900 text-sm">
              Reconciliation Check
            </div>
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-6 py-3">Metric</th>
                  <th className="px-6 py-3 text-right">Excel Total</th>
                  <th className="px-6 py-3 text-right">Generated PDFs</th>
                  <th className="px-6 py-3 text-right">Diff</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr>
                  <td className="px-6 py-2.5">Employees / PDFs</td>
                  <td className="px-6 py-2.5 text-right font-mono">{recon.excel_employee_count}</td>
                  <td className="px-6 py-2.5 text-right font-mono">{recon.generated_pdf_count}</td>
                  <td className="px-6 py-2.5 text-right font-mono">{recon.generated_pdf_count - recon.excel_employee_count}</td>
                </tr>
                <tr>
                  <td className="px-6 py-2.5">Gross Salary</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.excel_gross_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.generated_gross_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.gross_diff)}</td>
                </tr>
                <tr>
                  <td className="px-6 py-2.5">Total Deductions</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.excel_deduction_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.generated_deduction_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.deduction_diff)}</td>
                </tr>
                <tr className="bg-slate-50 font-bold">
                  <td className="px-6 py-2.5">Net Salary</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.excel_net_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono text-emerald-700">₹ {formatINR(recon.generated_net_total)}</td>
                  <td className="px-6 py-2.5 text-right font-mono">₹ {formatINR(recon.net_diff)}</td>
                </tr>
              </tbody>
            </table>
            {recon.discrepancies?.length > 0 && (
              <div className="p-4 bg-red-50 border-t border-red-200 text-xs text-red-700 space-y-1">
                {recon.discrepancies.map((d, i) => <p key={i}>• {d}</p>)}
                {(recon.failed_employees || []).map((fe, i) => (
                  <p key={`fe-${i}`} className="font-mono">Row {fe.excel_row_number} ({fe.employee_code || 'N/A'}): {fe.error}</p>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Employee Breakdown & Edit Modal */}
      {inspectRow && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-hidden flex flex-col">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="font-bold text-slate-900">{inspectRow.employee_name || 'Unnamed'} ({inspectRow.employee_code || 'No ID'})</h3>
                <p className="text-xs text-slate-500">Excel Row #{inspectRow.excel_row_number}</p>
              </div>
              <button onClick={() => setInspectRow(null)} className="p-1.5 rounded-lg hover:bg-slate-100"><X className="w-5 h-5" /></button>
            </div>
            <div className="p-6 overflow-y-auto space-y-5 text-sm">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="border border-slate-200 rounded-xl p-4">
                  <p className="text-xs font-bold uppercase text-slate-500 mb-2">Applicable Earnings</p>
                  {Object.entries(inspectRow.calculation.earnings || {}).map(([k, v]) => (
                    <div key={k} className="flex justify-between py-1 text-xs border-b border-slate-50 last:border-0">
                      <span className="capitalize">{k.replace(/_/g, ' ')}</span>
                      <span className="font-mono">₹ {formatINR(v)}</span>
                    </div>
                  ))}
                  <div className="flex justify-between pt-2 mt-2 border-t font-bold text-xs">
                    <span>Gross</span>
                    <span className="font-mono">₹ {formatINR(inspectRow.calculation.calculated_gross)}</span>
                  </div>
                </div>
                <div className="border border-slate-200 rounded-xl p-4">
                  <p className="text-xs font-bold uppercase text-slate-500 mb-2">Employee Deductions</p>
                  {Object.entries(inspectRow.calculation.deductions || {}).length === 0 ? (
                    <p className="text-xs text-slate-400">None applicable</p>
                  ) : Object.entries(inspectRow.calculation.deductions).map(([k, v]) => (
                    <div key={k} className="flex justify-between py-1 text-xs border-b border-slate-50 last:border-0">
                      <span className="capitalize">{k.replace(/_/g, ' ')}</span>
                      <span className="font-mono">₹ {formatINR(v)}</span>
                    </div>
                  ))}
                  <div className="flex justify-between pt-2 mt-2 border-t font-bold text-xs">
                    <span>Total Deductions</span>
                    <span className="font-mono">₹ {formatINR(inspectRow.calculation.calculated_deductions)}</span>
                  </div>
                </div>
              </div>

              {inspectRow.calculation.not_applicable_components?.length > 0 && (
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600">
                  <strong>Excluded (NA / Blank):</strong>{' '}
                  {inspectRow.calculation.not_applicable_components.map((c) => c.replace(/_/g, ' ')).join(', ')}
                </div>
              )}

              <div className="space-y-2">
                <p className="text-xs font-bold uppercase text-slate-500">Edit Raw Values & Revalidate</p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {Object.entries(inspectRow.raw_data || {}).map(([col, val]) => (
                    <div key={col} className="space-y-1">
                      <label className="text-[10px] font-bold text-slate-500 truncate block">{col}</label>
                      <input
                        type="text"
                        defaultValue={val ?? ''}
                        onChange={(e) => {
                          const v = e.target.value
                          setRowOverrides((prev) => ({
                            ...prev,
                            [inspectRow.excel_row_number]: {
                              ...(prev[inspectRow.excel_row_number] || {}),
                              [col]: v,
                            },
                          }))
                        }}
                        className="w-full px-2.5 py-1 rounded-lg border border-slate-200 text-xs"
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="px-6 py-4 border-t border-slate-200 flex justify-end gap-3">
              <button onClick={() => setInspectRow(null)} className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-bold">Close</button>
              <button
                disabled={busy}
                onClick={async () => {
                  await runRevalidate(mapping, rowOverrides)
                  setInspectRow(null)
                }}
                className="btn-primary text-xs"
              >
                Save & Revalidate
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
