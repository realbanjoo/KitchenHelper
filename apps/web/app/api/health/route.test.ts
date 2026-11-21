import { describe, expect, it } from "vitest";
import { GET } from "./route";

describe("GET /api/health", () => {
  it("returns ok with the version and nothing else", async () => {
    const response = GET();
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toContain("application/json");
    const body: unknown = await response.json();
    expect(body).toEqual({ status: "ok", version: expect.any(String) });
    expect(Object.keys(body as object).sort()).toEqual(["status", "version"]);
  });
});
