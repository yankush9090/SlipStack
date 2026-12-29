import React, { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Mail, Lock, User, Phone, Briefcase, Users, ArrowRight, Loader2, CheckCircle2 } from 'lucide-react'
import AuthLayout from '../components/AuthLayout'
import { supabase } from '../lib/supabase'

const Register = () => {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [step, setStep] = useState(1) // 1: Role Selection, 2: Details
  const [role, setRole] = useState('')
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    fullName: '',
    phone: ''
  })
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(false)

  const handleRegister = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    
    const timeoutId = setTimeout(() => {
      setLoading(false);
      setError('Registration is taking longer than expected. Please check your connection or try again.');
    }, 7000);

    try {
      // 1. Create User in Supabase Auth
      const { data: authData, error: authError } = await supabase.auth.signUp({
        email: formData.email,
        password: formData.password,
        options: {
          data: {
            full_name: formData.fullName,
            role: role
          }
        }
      })
      
      if (authError) throw authError

      // 2. Insert/Update profiles table (Upsert handles the trigger case)
      const { error: profileError } = await supabase
        .from('profiles')
        .upsert({
          id: authData.user.id,
          full_name: formData.fullName,
          phone_number: formData.phone,
          role: role,
          is_verified: true
        })
      
      if (profileError) throw profileError

      clearTimeout(timeoutId);
      setSuccess(true)
    } catch (err) {
      clearTimeout(timeoutId);
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  if (step === 1) {
    return (
      <AuthLayout 
        title="Create your account" 
        subtitle="Choose the role that best describes your needs"
      >
        <div className="space-y-4">
          <button 
            onClick={() => { setRole('HR'); setStep(2); }}
            className="w-full p-4 rounded-xl border-2 border-slate-100 hover:border-emerald-500 hover:bg-emerald-50/50 transition-all text-left group"
          >
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-lg bg-emerald-100 flex items-center justify-center text-emerald-600 group-hover:bg-emerald-500 group-hover:text-white transition-colors">
                <Briefcase className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900">HR Manager</h3>
                <p className="text-sm text-slate-500">Manage payroll for a single company</p>
              </div>
            </div>
          </button>

          <button 
            onClick={() => { setRole('vendor'); setStep(2); }}
            className="w-full p-4 rounded-xl border-2 border-slate-100 hover:border-emerald-500 hover:bg-emerald-50/50 transition-all text-left group"
          >
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-lg bg-emerald-100 flex items-center justify-center text-emerald-600 group-hover:bg-emerald-500 group-hover:text-white transition-colors">
                <Users className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-bold text-slate-900">Payroll Vendor</h3>
                <p className="text-sm text-slate-500">Manage payroll for multiple client companies</p>
              </div>
            </div>
          </button>

          <div className="text-center mt-6">
            <p className="text-sm text-slate-500">
              Already have an account?{' '}
              <Link to="/login" className="text-emerald-600 hover:text-emerald-700 font-bold">
                Sign In
              </Link>
            </p>
          </div>
        </div>
      </AuthLayout>
    )
  }

  if (success) {
    return (
      <AuthLayout 
        title="Account Created!" 
        subtitle="Your account is ready to use"
      >
        <div className="text-center space-y-6">
          <div className="flex justify-center">
            <div className="w-20 h-20 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600">
              <CheckCircle2 className="w-10 h-10" />
            </div>
          </div>
          <p className="text-slate-600">
            Congratulations! Your account has been successfully created. You can now log in to your dashboard.
          </p>
          <button 
            onClick={() => navigate('/login')}
            className="btn-primary w-full"
          >
            Proceed to Login
          </button>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout 
      title={`${role === 'HR' ? 'HR' : 'Vendor'} Registration`} 
      subtitle="Enter your details to create your secure account"
    >
      <form onSubmit={handleRegister} className="space-y-4">
        {error && (
          <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-600 text-sm">
            {error}
          </div>
        )}
        
        <div className="space-y-2">
          <label className="text-sm font-medium text-slate-700">Full Name</label>
          <div className="relative">
            <User className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input 
              type="text" 
              required
              className="input-field pl-10" 
              placeholder="John Doe"
              value={formData.fullName}
              onChange={(e) => setFormData({...formData, fullName: e.target.value})}
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-medium text-slate-700">Email Address</label>
          <div className="relative">
            <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input 
              type="email" 
              required
              className="input-field pl-10" 
              placeholder="john@example.com"
              value={formData.email}
              onChange={(e) => setFormData({...formData, email: e.target.value})}
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-medium text-slate-700">Phone Number</label>
          <div className="relative">
            <Phone className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input 
              type="tel" 
              required
              className="input-field pl-10" 
              placeholder="+1 (555) 000-0000"
              value={formData.phone}
              onChange={(e) => setFormData({...formData, phone: e.target.value})}
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-medium text-slate-700">Password</label>
          <div className="relative">
            <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input 
              type="password" 
              required
              className="input-field pl-10" 
              placeholder="••••••••"
              value={formData.password}
              onChange={(e) => setFormData({...formData, password: e.target.value})}
            />
          </div>
        </div>

        <button 
          disabled={loading}
          type="submit" 
          className="btn-primary w-full flex items-center justify-center gap-2 group"
        >
          {loading ? (
            <Loader2 className="w-5 h-5 animate-spin" />
          ) : (
            <>
              Create Account 
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </>
          )}
        </button>

        <button 
          type="button"
          onClick={() => setStep(1)}
          className="w-full text-center text-sm text-slate-500 hover:text-slate-700"
        >
          Back to role selection
        </button>
      </form>
    </AuthLayout>
  )
}

export default Register
