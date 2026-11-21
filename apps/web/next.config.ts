import { execFileSync } from "node:child_process";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

function gitVersion(): string {
  try {
    return execFileSync("git", ["rev-parse", "HEAD"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return "dev";
  }
}

const nextConfig: NextConfig = {
  // Keep `next dev` from writing an AGENTS.md into the app.
  agentRules: false,
  env: { APP_VERSION: gitVersion() },
  transpilePackages: ["@kitchen/i18n"],
};

export default createNextIntlPlugin()(nextConfig);
