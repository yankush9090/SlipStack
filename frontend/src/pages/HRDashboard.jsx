import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import DashboardHeader from '../components/DashboardHeader'

// HR Pages
import HROverview from './hr/HROverview'
import HRCompanyProfile from './hr/HRCompanyProfile'
import HREmployees from './hr/HREmployees'
import HRSlips from './hr/HRSlips'
import HRSettings from './hr/HRSettings'
import HRBulkUpload from './hr/HRBulkUpload'
import PayrollBatches from './PayrollBatches'

const HRDashboard = ({ profile }) => {
  return (
    <div className="flex bg-slate-50 min-h-screen">
      <Sidebar role={profile?.role || 'HR'} />
      
      <div className="flex-1 flex flex-col min-w-0">
        <DashboardHeader title="HR Dashboard" profile={profile} />
        
        <main className="flex-1 p-8 overflow-auto">
          <Routes>
            <Route path="/" element={<HROverview profile={profile} />} />
            <Route path="/company" element={<HRCompanyProfile profile={profile} />} />
            <Route path="/employees" element={<HREmployees profile={profile} />} />
            <Route path="/slips" element={<HRSlips profile={profile} />} />
            <Route path="/upload" element={<HRBulkUpload profile={profile} />} />
            <Route path="/batches" element={<PayrollBatches title="Payroll Batches" />} />
            <Route path="/settings" element={<HRSettings profile={profile} />} />
            <Route path="*" element={<Navigate to="/hr" />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

export default HRDashboard
