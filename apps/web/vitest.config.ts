import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    env: { APP_VERSION: "test" },
    // next-intl imports "next/server" without an extension, which Node's ESM
    // resolver rejects; inlining lets Vite resolve it.
    server: { deps: { inline: ["next-intl"] } },
  },
});
