"use client";

import { createAuthClient } from "@neon/auth/next";

// Talks to the same-origin proxy in app/api/auth/[...path].
export const authClient = createAuthClient();
