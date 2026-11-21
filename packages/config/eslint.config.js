import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  globalIgnores([
    "factory/",
    ".factory-bootstrap/",
    ".claude/",
    ".worktrees/",
    ".github/workflows/factory-*.yml",
    "pnpm-lock.yaml",
    "**/node_modules/",
    "**/dist/",
    "**/.next/",
    "**/out/",
    "**/build/",
    "**/.turbo/",
    "**/coverage/",
  ]),
  js.configs.recommended,
  {
    files: ["**/*.{ts,tsx,mts,cts}"],
    extends: [tseslint.configs.recommended],
  },
);
