"use client";

import { useEffect } from "react";
import { API_URL } from "@/lib/api";

/**
 * The backend sleeps when idle and takes up to a minute to wake. Pinging it as soon
 * as any page opens lets it wake while the visitor reads or signs in.
 */
export default function BackendWarmup() {
  useEffect(() => {
    if (sessionStorage.getItem("backend-warmed")) return;
    sessionStorage.setItem("backend-warmed", "1");
    // no-cors: only the request matters, so preview origins outside CORS_ORIGINS work too.
    fetch(`${API_URL}/health`, { mode: "no-cors", cache: "no-store" }).catch(() => {});
  }, []);
  return null;
}
