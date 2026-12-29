import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import DashboardHeader from '../components/DashboardHeader'

// Vendor Pages
import VendorOverview from './vendor/VendorOverview';
import VendorClients from './vendor/VendorClients';
import VendorBulkUpload from './vendor/VendorBulkUpload';
import VendorSettings from './vendor/VendorSettings';
import VendorSlips from './vendor/VendorSlips';
import PayrollBatches from './PayrollBatches';

const VendorDashboard = ({ profile }) => {
  return (
    <div className="flex bg-slate-50 min-h-screen">
      <Sidebar role={profile?.role || 'vendor'} />
      
      <div className="flex-1 flex flex-col min-w-0">
        <DashboardHeader title="Vendor Dashboard" profile={profile} />
        
        <main className="flex-1 p-8 overflow-auto">
          <Routes>
            <Route path="/" element={<VendorOverview profile={profile} />} />
            <Route path="/clients" element={<VendorClients profile={profile} />} />
            <Route path="/upload" element={<VendorBulkUpload profile={profile} />} />
            <Route path="/batches" element={<PayrollBatches title="Client Payroll Batches" />} />
            <Route path="/slips" element={<VendorSlips profile={profile} />} />
            <Route path="/settings" element={<VendorSettings profile={profile} />} />
            <Route path="*" element={<Navigate to="/vendor" />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

export default VendorDashboard
