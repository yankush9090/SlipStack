import React from 'react';

export const LogoIcon = ({ className = "w-8 h-8" }) => (
  <svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" className={className}>
    <path 
      d="M80.5,35.5 c0,-14 -11,-22 -29.5,-22 c-18.5,0 -29.5,8 -29.5,22 c0,14 47.5,10 47.5,29 c0,19 -11,27 -29.5,27 c-18.5,0 -29.5,-8 -29.5,-27" 
      stroke="#50D4B2" 
      strokeWidth="24" 
      strokeLinecap="round" 
    />
  </svg>
);

export const LogoText = ({ className = "text-xl font-bold tracking-tight text-white" }) => (
  <span className={className} style={{ color: '#50D4B2', letterSpacing: '0.1em' }}>
    SLIPSTACK
  </span>
);
