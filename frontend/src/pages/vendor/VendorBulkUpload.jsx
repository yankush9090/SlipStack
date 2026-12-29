import React, { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { supabase } from '../../lib/supabase'
import PayrollWizard from '../../components/PayrollWizard'

const VendorBulkUpload = ({ profile }) => {
  const location = useLocation()
  const navigate = useNavigate()
  const [companies, setCompanies] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchCompanies = async () => {
      try {
        const { data } = await supabase
          .from('vendor_companies')
          .select('company_id, companies(*)')
          .eq('vendor_id', profile.id)
        const list = (data || []).map((d) => d.companies).filter(Boolean)
        setCompanies(list)
      } finally {
        setLoading(false)
      }
    }
    if (profile?.id) fetchCompanies()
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
      initialCompanyId={location.state?.selectedCompanyId || companies[0]?.id || ''}
      title="Bulk Payroll Upload"
      subtitle="Select a client company and run the validated, reconciled payroll automation workflow."
      onViewBatches={() => navigate('/vendor/batches')}
    />
  )
}

export default VendorBulkUpload
