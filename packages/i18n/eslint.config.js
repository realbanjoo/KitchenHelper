import baseConfig from "@kitchen/config/eslint";
import { defineConfig } from "eslint/config";

export default defineConfig(baseConfig, {
  files: ["src/**/*.ts", "scripts/**/*.ts"],
  rules: {
    "no-restricted-imports": [
      "error",
      {
        patterns: [
          {
            group: ["@kitchen/*"],
            message: "@kitchen/i18n must not import other @kitchen/* packages.",
          },
        ],
      },
    ],
  },
});
