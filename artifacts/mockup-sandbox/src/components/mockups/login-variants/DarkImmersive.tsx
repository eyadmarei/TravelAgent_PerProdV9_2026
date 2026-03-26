import React, { useState } from 'react';
import { User, Lock, AlertCircle } from 'lucide-react';

export default function DarkImmersive() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    // Demo login action
  };

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden bg-gradient-to-br from-[#0B1F3B] to-[#0d2a4a] text-white selection:bg-[#F7931E]/30 font-sans">
      
      {/* Background Texture - Inline SVG pattern for scattered tiny dots */}
      <div 
        className="absolute inset-0 z-0 opacity-20 pointer-events-none"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg width='20' height='20' viewBox='0 0 20 20' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='%23ffffff' fill-opacity='1' fill-rule='evenodd'%3E%3Ccircle cx='3' cy='3' r='1'/%3E%3Ccircle cx='13' cy='13' r='1'/%3E%3C/g%3E%3C/svg%3E")`,
        }}
      />

      <div className="relative z-10 w-full max-w-md mx-4">
        {/* Glass Card */}
        <div className="bg-white/10 backdrop-blur-md border border-white/20 rounded-2xl px-10 py-12 shadow-2xl">
          
          <div className="text-center mb-8">
            <img 
              src="/__mockup/images/arab_travel_logo.png" 
              alt="Arab Travel Logo" 
              className="w-20 h-20 object-contain mx-auto mb-4 drop-shadow-lg"
              onError={(e) => {
                // Fallback if __mockup path doesn't work in regular preview
                (e.target as HTMLImageElement).src = "/images/arab_travel_logo.png";
              }}
            />
            <h1 className="text-2xl font-semibold text-white tracking-tight mb-1">
              Travel Book Pro
            </h1>
            <p className="text-sm text-slate-300/70 font-medium tracking-wide">
              Arabi Travel · Since 1964
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            {/* Alert */}
            <div className="flex items-start gap-3 bg-red-500/20 border border-red-400/30 p-3 rounded-lg text-red-200">
              <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
              <p className="text-sm leading-relaxed">
                Invalid credentials. Please verify your username and password and try again.
              </p>
            </div>

            <div className="space-y-4">
              <div>
                <label className="block text-white/70 text-xs font-semibold uppercase tracking-wider mb-1.5 ml-1">
                  Username
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none">
                    <User className="w-5 h-5 text-white/60" />
                  </div>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full bg-white/10 border border-white/20 text-white placeholder-white/40 rounded-lg py-3 pl-11 pr-4 focus:outline-none focus:ring-2 focus:ring-[#F7931E]/50 focus:border-[#F7931E]/50 transition-all duration-200"
                    placeholder="Enter your username"
                  />
                </div>
              </div>

              <div>
                <label className="block text-white/70 text-xs font-semibold uppercase tracking-wider mb-1.5 ml-1">
                  Password
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none">
                    <Lock className="w-5 h-5 text-white/60" />
                  </div>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full bg-white/10 border border-white/20 text-white placeholder-white/40 rounded-lg py-3 pl-11 pr-4 focus:outline-none focus:ring-2 focus:ring-[#F7931E]/50 focus:border-[#F7931E]/50 transition-all duration-200"
                    placeholder="Enter your password"
                  />
                </div>
              </div>
            </div>

            <div className="pt-2">
              <button
                type="submit"
                className="w-full bg-[#F7931E] hover:bg-[#F7931E]/90 text-white font-semibold py-3 px-4 rounded-lg shadow-lg shadow-[#9a4b00]/30 transition-all duration-200 transform hover:-translate-y-0.5 focus:outline-none focus:ring-2 focus:ring-[#F7931E] focus:ring-offset-2 focus:ring-offset-[#0B1F3B]"
              >
                Sign In
              </button>
            </div>
          </form>

          <div className="mt-8 text-center">
            <button className="text-white/40 hover:text-white/70 text-sm font-medium transition-colors duration-200 underline decoration-white/20 underline-offset-4">
              Initialize Demo Data
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
