import React, { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { supabase } from './lib/supabase'

// Pages
import Login from './pages/Login'
import Register from './pages/Register'
import HRDashboard from './pages/HRDashboard'
import VendorDashboard from './pages/VendorDashboard'
import AdminDashboard from './pages/AdminDashboard'
import AccountPaused from './pages/AccountPaused'
import ForgotPassword from './pages/ForgotPassword'
import ResetPassword from './pages/ResetPassword'

// Loading Component
const LoadingScreen = () => (
  <div className="min-h-screen flex items-center justify-center bg-slate-50">
    <div className="flex flex-col items-center gap-4">
      <div className="w-12 h-12 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" />
      <p className="text-slate-500 font-medium">Loading SlipStack...</p>
    </div>
  </div>
)

function App() {
  const [session, setSession] = useState(null)
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const mountedRef = React.useRef(true)

  React.useEffect(() => {
    return () => { mountedRef.current = false }
  }, [])

  const loadingRef = React.useRef(loading)
  loadingRef.current = loading

  const fetchingRef = React.useRef(false)

  const profileRef = React.useRef(profile)
  profileRef.current = profile

  useEffect(() => {
    let mounted = true

    const getInitialSession = async () => {
      // Global Safety Timeout: Increased to 10s for slow connections, will force-fail to unstick UI
      const bootTimeout = setTimeout(() => {
        if (mounted && loadingRef.current) {
          console.warn("App: Boot taking too long, force-starting UI.");
          setLoading(false);
        }
      }, 10000);

      try {
        const { data: { session: initialSession }, error: sessionError } = await supabase.auth.getSession()
        
        if (sessionError) {
          console.error("Session fetch error:", sessionError);
          if (mounted) setLoading(false);
          clearTimeout(bootTimeout);
          return
        }

        if (!mounted) {
          clearTimeout(bootTimeout);
          return
        }
        
        setSession(initialSession)
        
        if (initialSession) {
          await fetchProfile(initialSession.user.id)
        } else {
          setLoading(false)
        }
      } catch (err) {
        console.error("App: Initialization error", err);
        if (mounted) setLoading(false);
      } finally {
        clearTimeout(bootTimeout);
      }
    }

    getInitialSession()

    const { data: { subscription } } = supabase.auth.onAuthStateChange(async (event, currentSession) => {
      if (!mounted) return
      
      setSession(currentSession)
      
      if ((event === 'SIGNED_IN' || event === 'INITIAL_SESSION') && currentSession) {
        if (!profileRef.current || profileRef.current.id !== currentSession.user.id) {
          await fetchProfile(currentSession.user.id)
        }
      } else if (event === 'SIGNED_OUT') {
        setProfile(null)
        setLoading(false)
        // Clear all profile caches on sign out for security
        Object.keys(localStorage).forEach(key => {
          if (key.startsWith('profile_')) localStorage.removeItem(key)
        })
      }
    })

    return () => {
      mounted = false
      subscription.unsubscribe()
    }
  }, [])

  const fetchProfile = async (uid, retryCount = 0) => {
    if (!uid) return
    if (fetchingRef.current && retryCount === 0) return
    
    fetchingRef.current = true
    
    // Attempt to load from cache first for instant UI
    if (retryCount === 0) {
      try {
        const cached = localStorage.getItem(`profile_${uid}`)
        if (cached) {
          const parsed = JSON.parse(cached)
          setProfile(parsed)
          setLoading(false) // Release loading immediately if we have a cache
        } else {
          setLoading(true)
        }
      } catch (e) {
        setLoading(true)
      }
    }

    try {
      const { data, error } = await supabase
        .from('profiles')
        .select('*')
        .eq('id', uid)
        .maybeSingle()
      
      if (error) {
        console.error('App: Profile fetch error:', error);
        if (retryCount < 2) {
          setTimeout(() => fetchProfile(uid, retryCount + 1), 1000);
          return;
        }
      }
      
      if (data) {
        setProfile(data)
        // Save to cache
        localStorage.setItem(`profile_${uid}`, JSON.stringify(data))
      } else if (!error) {
        setProfile(null)
      }
    } catch (err) {
      console.error('App: fetchProfile critical failure:', err)
    } finally {
      setLoading(false)
      fetchingRef.current = false
    }
  }

  const isPublicRoute = ['/', '/login', '/register', '/forgot-password', '/reset-password'].includes(window.location.pathname);

  if (loading && session && !isPublicRoute) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50">
        <LoadingScreen />
        <p className="text-slate-400 text-xs mt-4 italic">Connecting to secure database...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4">
        <div className="max-w-md w-full bg-white rounded-xl shadow-sm border border-slate-200 p-8 text-center">
          <h2 className="text-xl font-bold text-red-600 mb-2">Session Error</h2>
          <p className="text-slate-600 mb-6">{error}</p>
          <button 
            onClick={async () => {
              await supabase.auth.signOut();
              window.location.href = '/login';
            }}
            className="w-full py-3 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl transition-all"
          >
            Clear Session & Login
          </button>
        </div>
      </div>
    )
  }

  return (
    <BrowserRouter>
      <Routes>
        {/* Public Routes */}
        <Route 
          path="/login" 
          element={<Login />} 
        />
        <Route 
          path="/register" 
          element={<Register />} 
        />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />

        {/* Protected Dashboard Switcher */}
        <Route 
          path="/dashboard" 
          element={
            !session ? <Navigate to="/login" replace /> : 
            loading ? <LoadingScreen /> :
            // If we have a session and loading is false, but still no profile, 
            // it means the fetch finished but returned nothing. Only THEN redirect.
            !profile ? (
              <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4">
                <div className="max-w-md w-full bg-white rounded-xl shadow-sm border border-slate-200 p-8 text-center">
                  <h2 className="text-xl font-bold text-slate-900 mb-2">Profile Not Found</h2>
                  <p className="text-slate-600 mb-6">We found your account but couldn't load your profile details. This usually happens if the setup is incomplete.</p>
                  <button 
                    onClick={async () => {
                      await supabase.auth.signOut();
                      window.location.href = '/login';
                    }}
                    className="btn-primary w-full"
                  >
                    Back to Login
                  </button>
                </div>
              </div>
            ) :
            profile.is_paused ? <Navigate to="/paused" replace /> :
            (profile.role?.toLowerCase() === 'super_admin' || profile.role?.toLowerCase() === 'admin') ? <Navigate to="/admin" replace /> :
            profile.role?.toLowerCase() === 'vendor' ? <Navigate to="/vendor" replace /> :
            profile.role?.toLowerCase() === 'hr' ? <Navigate to="/hr" replace /> :
            <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4">
              <div className="max-w-md w-full bg-white rounded-xl shadow-sm border border-slate-200 p-8 text-center">
                <h2 className="text-xl font-bold text-slate-900 mb-2">Invalid Role</h2>
                <p className="text-slate-600 mb-6">Your account has an unrecognized role: <span className="font-mono bg-slate-100 px-2 rounded">{profile.role}</span></p>
                <button 
                  onClick={async () => {
                    await supabase.auth.signOut();
                    window.location.href = '/login';
                  }}
                  className="btn-primary w-full"
                >
                  Logout & Try Again
                </button>
              </div>
            </div>
          } 
        />

        {/* Role-Specific Dashboards */}
        <Route 
          path="/hr/*" 
          element={
            !session ? <Navigate to="/login" replace /> :
            loading ? <LoadingScreen /> :
            !profile ? <Navigate to="/dashboard" replace /> :
            profile.is_paused ? <Navigate to="/paused" replace /> : 
            profile.role?.toLowerCase() === 'hr' ? <HRDashboard profile={profile} /> : 
            <Navigate to="/dashboard" replace />
          } 
        />
        <Route 
          path="/vendor/*" 
          element={
            !session ? <Navigate to="/login" replace /> :
            loading ? <LoadingScreen /> :
            !profile ? <Navigate to="/dashboard" replace /> :
            profile.is_paused ? <Navigate to="/paused" replace /> : 
            profile.role?.toLowerCase() === 'vendor' ? <VendorDashboard profile={profile} /> : 
            <Navigate to="/dashboard" replace />
          } 
        />
        <Route 
          path="/admin/*" 
          element={
            !session ? <Navigate to="/login" replace /> :
            loading ? <LoadingScreen /> :
            !profile ? <Navigate to="/dashboard" replace /> :
            profile.is_paused ? <Navigate to="/paused" replace /> : 
            (profile.role?.toLowerCase() === 'super_admin' || profile.role?.toLowerCase() === 'admin') ? <AdminDashboard profile={profile} /> : 
            <Navigate to="/dashboard" replace />
          } 
        />
        
        <Route path="/paused" element={<AccountPaused />} />

        {/* Root Fallback - Always start at Login */}
        <Route path="/" element={<Navigate to="/login" replace />} />
        
        {/* Catch-all */}
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
