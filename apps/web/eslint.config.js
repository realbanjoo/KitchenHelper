import baseConfig from "@kitchen/config/eslint";
import { defineConfig } from "eslint/config";

export default defineConfig(
  baseConfig,
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "@kitchen/*",
                "!@kitchen/i18n",
                "!@kitchen/i18n/*",
                "!@kitchen/domain",
                "!@kitchen/domain/*",
              ],
              message:
                "apps/web may import only @kitchen/i18n and @kitchen/domain.",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["**/*.tsx"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXText[value=/\\S/]",
          message:
            "Do not write literal text in JSX; put it in the @kitchen/i18n catalogs and use useTranslations.",
        },
      ],
    },
  },
);
