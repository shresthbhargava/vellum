"use client";

import React from "react";
import { FileWarning, Search, Hourglass } from "lucide-react";

export default function Problem() {
  return (
    <section
      id="problem"
      className="bg-white text-black py-28 md:py-40 border-b border-black flex flex-col justify-center font-sans relative"
    >
      <div className="max-w-7xl mx-auto w-full px-6 flex flex-col gap-20">
        
        {/* 3 Problem Cards */}
        <div className="flex flex-col gap-8">
          <div>
            <span className="text-[11px] font-bold tracking-widest text-[#f5a623] uppercase">
              01 / THE BOTTLENECK
            </span>
            <h2 className="font-serif text-4xl sm:text-5xl font-bold tracking-tight mt-2">
              WHY THE LEGACY PROCESS FAILS
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            
            {/* Problem Card 1 */}
            <div className="border border-black p-8 flex flex-col gap-6 rounded-none">
              <div className="w-10 h-10 border border-black flex items-center justify-center text-black">
                <FileWarning className="w-5 h-5" />
              </div>
              <div className="space-y-2">
                <h4 className="text-lg font-bold tracking-wide uppercase">
                  Fragmented Inputs
                </h4>
                <p className="text-[13px] text-black leading-relaxed">
                  Ideas are scattered across voice notes, design screenshots, PDF reports, and messy Slack threads. Collating these formats manually results in information loss and architectural gaps.
                </p>
              </div>
            </div>

            {/* Problem Card 2 */}
            <div className="border border-black p-8 flex flex-col gap-6 rounded-none">
              <div className="w-10 h-10 border border-black flex items-center justify-center text-black">
                <Search className="w-5 h-5" />
              </div>
              <div className="space-y-2">
                <h4 className="text-lg font-bold tracking-wide uppercase">
                  Manual Research
                </h4>
                <p className="text-[13px] text-black leading-relaxed">
                  Mapping industry-standard compliance parameters, RACI metrics, and regulatory checks requires hours of manual cross-referencing against outdated spreadsheets and web guides.
                </p>
              </div>
            </div>

            {/* Problem Card 3 */}
            <div className="border border-black p-8 flex flex-col gap-6 rounded-none">
              <div className="w-10 h-10 border border-black flex items-center justify-center text-black">
                <Hourglass className="w-5 h-5" />
              </div>
              <div className="space-y-2">
                <h4 className="text-lg font-bold tracking-wide uppercase">
                  Slow Documentation
                </h4>
                <p className="text-[13px] text-black leading-relaxed">
                  Drafting, formatting, and refining the actual Business Requirements Document is a grueling process that takes weeks, creating massive engineering delays before code is even written.
                </p>
              </div>
            </div>

          </div>
        </div>

      </div>
    </section>
  );
}
