import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import proxy from "./proxy";

function requestRoot(headers: Record<string, string> = {}) {
  return new NextRequest("http://localhost:3000/", { headers });
}

function redirectPath(response: Response) {
  const location = response.headers.get("location");
  return location === null ? null : new URL(location).pathname;
}

describe("locale negotiation for /", () => {
  it("redirects to the locale stored in the cookie", () => {
    const response = proxy(
      requestRoot({ cookie: "NEXT_LOCALE=en", "accept-language": "fr" }),
    );
    expect(response.status).toBeGreaterThanOrEqual(300);
    expect(response.status).toBeLessThan(400);
    expect(redirectPath(response)).toBe("/en");
  });

  it("uses Accept-Language when there is no cookie", () => {
    const response = proxy(requestRoot({ "accept-language": "en-GB" }));
    expect(redirectPath(response)).toBe("/en");
  });

  it("falls back to /fr without cookie or header", () => {
    const response = proxy(requestRoot());
    expect(redirectPath(response)).toBe("/fr");
  });

  it("ignores an invalid cookie and uses the header", () => {
    const response = proxy(
      requestRoot({ cookie: "NEXT_LOCALE=de", "accept-language": "en-GB" }),
    );
    expect(redirectPath(response)).toBe("/en");
  });

  it("ignores an invalid cookie and falls back to /fr", () => {
    const response = proxy(requestRoot({ cookie: "NEXT_LOCALE=de" }));
    expect(redirectPath(response)).toBe("/fr");
  });
});
