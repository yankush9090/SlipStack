import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import DashboardHeader from '../components/DashboardHeader'

// Admin Pages
import AdminOverview from './admin/AdminOverview'
import AdminUsers from './admin/AdminUsers'
import AdminCompanies from './admin/AdminCompanies'
import AdminSettings from './admin/AdminSettings'

const AdminDashboard = ({ profile }) => {
  return (
    <div className="flex bg-slate-50 min-h-screen">
      <Sidebar role="super_admin" />
      
      <div className="flex-1 flex flex-col min-w-0">
        <DashboardHeader title="System Administration" profile={profile} />
        
        <main className="flex-1 p-8 overflow-auto">
          <Routes>
            <Route path="/" element={<AdminOverview profile={profile} />} />
            <Route path="/users" element={<AdminUsers profile={profile} />} />
            <Route path="/companies" element={<AdminCompanies profile={profile} />} />
            <Route path="/settings" element={<AdminSettings profile={profile} />} />
            <Route path="*" element={<Navigate to="/admin" />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

export default AdminDashboard
