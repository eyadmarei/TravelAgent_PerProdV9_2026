import React, { useState } from "react";
import { User, Lock, AlertCircle } from "lucide-react";

export function SplitPanel() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showError, setShowError] = useState(true);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!username || !password) {
      setShowError(true);
    }
  };

  return (
    <div className="flex min-h-screen font-sans">
      {/* Left Panel */}
      <div className="hidden lg:flex lg:w-1/2 bg-[#0B1F3B] flex-col justify-between p-12 relative overflow-hidden">
        
        <div className="flex flex-col items-center justify-center h-full text-center z-10">
          <img 
            src="/__mockup/images/arab_travel_logo.png" 
            alt="Arabi Travel Logo" 
            className="w-24 h-24 object-contain mb-6"
          />
          <h1 className="text-white text-3xl font-bold tracking-tight mb-2">Arabi Travel</h1>
          <p className="text-slate-300 text-sm font-medium tracking-wide uppercase">Since 1964 · B2B Travel Management</p>
        </div>

        <div className="flex justify-center gap-4 z-10 pb-8">
          <div className="bg-white/10 backdrop-blur-sm text-white px-4 py-2 rounded-full text-sm font-medium border border-white/10">
            ✈ Flights
          </div>
          <div className="bg-white/10 backdrop-blur-sm text-white px-4 py-2 rounded-full text-sm font-medium border border-white/10">
            🏨 Hotels
          </div>
          <div className="bg-white/10 backdrop-blur-sm text-white px-4 py-2 rounded-full text-sm font-medium border border-white/10">
            🛂 Visas
          </div>
        </div>
      </div>

      {/* Right Panel */}
      <div className="w-full lg:w-1/2 flex items-center justify-center p-8 bg-white">
        <div className="w-full max-w-md space-y-8">
          <div className="text-center lg:text-left">
            <h2 className="text-3xl font-bold text-[#0B1F3B]">Welcome back</h2>
            <p className="mt-2 text-gray-500">Sign in to your account</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6 mt-8">
            {showError && (
              <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg flex items-center gap-3">
                <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0" />
                <p className="text-sm font-medium">Invalid username or password</p>
              </div>
            )}

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="username">
                  Username
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <User className="h-5 w-5 text-gray-400" />
                  </div>
                  <input
                    id="username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="block w-full pl-10 pr-3 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-[#0B1F3B] focus:border-[#0B1F3B] sm:text-sm transition-colors"
                    placeholder="Enter your username"
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="password">
                  Password
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <Lock className="h-5 w-5 text-gray-400" />
                  </div>
                  <input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="block w-full pl-10 pr-3 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-[#0B1F3B] focus:border-[#0B1F3B] sm:text-sm transition-colors"
                    placeholder="••••••••"
                  />
                </div>
              </div>
            </div>

            <button
              type="submit"
              className="w-full flex justify-center py-2.5 px-4 border border-transparent rounded-lg shadow-sm text-sm font-medium text-white bg-[#0B1F3B] hover:bg-[#0B1F3B]/90 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#0B1F3B] transition-colors"
            >
              Sign In
            </button>
          </form>

          <div className="mt-8 pt-6 border-t border-gray-100 text-center">
            <button className="text-sm font-medium text-orange-500 hover:text-orange-600 transition-colors">
              Initialize Demo Data
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
