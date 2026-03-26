import React, { useState } from "react";
import { AlertCircle } from "lucide-react";

export function MinimalFloat() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("Invalid credentials. Please try again.");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!username || !password) {
      setError("Please fill in all fields.");
    } else {
      setError("");
      // Proceed with login
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F5F2] p-6 font-sans">
      <div className="w-full max-w-sm">
        {/* Header */}
        <div className="flex flex-col items-center mb-12">
          <img
            src="/__mockup/images/arab_travel_logo.png"
            alt="Travel Book Pro Logo"
            className="w-16 h-16 object-contain mb-4"
          />
          <h1 className="text-xl font-medium text-gray-800 tracking-wide">
            Travel Book Pro
          </h1>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="mb-8 border-l-2 border-red-500 bg-red-50/50 p-4 flex items-start">
            <AlertCircle className="w-5 h-5 text-red-500 mt-0.5 mr-3 flex-shrink-0" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-8">
          <div className="flex flex-col">
            <label
              htmlFor="username"
              className="text-xs uppercase tracking-widest text-gray-400 mb-2"
            >
              Username
            </label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full bg-transparent border-0 border-b-2 border-gray-300 focus:border-[#0B1F3B] focus:ring-0 px-0 py-2 text-gray-800 transition-colors placeholder-gray-300"
              placeholder="Enter your username"
            />
          </div>

          <div className="flex flex-col">
            <label
              htmlFor="password"
              className="text-xs uppercase tracking-widest text-gray-400 mb-2"
            >
              Password
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full bg-transparent border-0 border-b-2 border-gray-300 focus:border-[#0B1F3B] focus:ring-0 px-0 py-2 text-gray-800 transition-colors placeholder-gray-300"
              placeholder="Enter your password"
            />
          </div>

          <button
            type="submit"
            className="w-full bg-[#0B1F3B] text-white rounded-none py-4 text-sm uppercase tracking-wider font-medium hover:bg-black transition-colors mt-4"
          >
            Log In
          </button>
        </form>

        {/* Footer */}
        <div className="mt-12 text-center">
          <hr className="border-gray-200 mb-6" />
          <button className="text-xs text-gray-500 hover:text-gray-800 transition-colors tracking-wide">
            Initialize Demo Data
          </button>
        </div>
      </div>
    </div>
  );
}
