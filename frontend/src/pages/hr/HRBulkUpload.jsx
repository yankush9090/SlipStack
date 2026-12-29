import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { supabase } from '../../lib/supabase'
import PayrollWizard from '../../components/PayrollWizard'

const HRBulkUpload = ({ profile }) => {
  const navigate = useNavigate()
  const [companies, setCompanies] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchCompany = async () => {
      try {
        const { data } = await supabase
          .from('companies')
          .select('*')
          .eq('created_by', profile.id)
        setCompanies(data || [])
      } finally {
        setLoading(false)
      }
    }
    if (profile?.id) fetchCompany()
  }, [profile?.id])

  if (loading) {
    return (
      <div className="py-20 flex justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-emerald-600" />
      </div>
    )
  }

  return (
    <PayrollWizard
      companies={companies}
      initialCompanyId={companies[0]?.id || ''}
      title="Generate Salary Slips"
      subtitle="Upload your monthly payroll sheet, map columns, validate, approve, and generate reconciled PDF slips."
      onViewBatches={() => navigate('/hr/batches')}
    />
  )
}

export default HRBulkUpload
