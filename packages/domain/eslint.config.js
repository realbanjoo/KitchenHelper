import { builtinModules } from "node:module";
import baseConfig from "@kitchen/config/eslint";
import { defineConfig } from "eslint/config";

const domainMessage =
  "@kitchen/domain must stay pure: no I/O, database or other @kitchen/* imports.";

export default defineConfig(baseConfig, {
  files: ["src/**/*.ts"],
  rules: {
    "no-restricted-imports": [
      "error",
      {
        paths: [
          ...builtinModules.filter((name) => !name.startsWith("node:")),
          "pg",
          "postgres",
          "drizzle-orm",
        ].map((name) => ({ name, message: domainMessage })),
        patterns: [
          {
            group: [
              "node:*",
              "pg/*",
              "postgres/*",
              "drizzle-orm/*",
              "@kitchen/*",
            ],
            message: domainMessage,
          },
        ],
      },
    ],
  },
});
