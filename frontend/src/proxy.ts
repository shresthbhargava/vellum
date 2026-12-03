import { auth } from "@/lib/auth/server";

// Also completes the OAuth return trip by exchanging the session verifier.
export default auth.middleware({
  loginUrl: "/sign-in",
  publicRoutes: ["/"],
});

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
