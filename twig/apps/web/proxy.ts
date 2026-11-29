import { NextResponse, type NextRequest } from "next/server";

// The API still verifies the session signature on authenticated requests.
const publicPages = new Set(["/", "/home", "/how-it-works", "/login", "/twig-cormorant.woff2"]);

export function proxy(request: NextRequest) {
  const signedIn = request.cookies.has("le_session");
  const pathname = request.nextUrl.pathname;

  if (!signedIn && !publicPages.has(pathname)) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  if (signedIn && pathname === "/login") {
    return NextResponse.redirect(new URL("/", request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!auth/|api/|_next/|favicon.ico).*)"],
};
