import React from 'react'
import { motion } from 'framer-motion'
import { LogoIcon, LogoText } from './Logo'

const AuthLayout = ({ children, title, subtitle }) => {
  return (
    <div className="min-h-screen flex items-center justify-center p-6 relative overflow-hidden">
      {/* Dynamic Background Elements */}
      <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-emerald-500/10 rounded-full blur-[100px]" />
      <div className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] bg-emerald-700/10 rounded-full blur-[100px]" />
      
      <motion.div 
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="w-full max-w-md glass p-8 rounded-2xl relative z-10"
      >
        <div className="mb-8 text-center">
          <div className="flex flex-col items-center justify-center mb-6 gap-2">
            <LogoIcon className="w-16 h-16" />
            <LogoText className="text-2xl font-bold" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
          <p className="text-slate-500 mt-2">{subtitle}</p>
        </div>
        
        {children}
      </motion.div>
    </div>
  )
}

export default AuthLayout
