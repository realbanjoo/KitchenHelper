import { readFileSync } from "node:fs";
import { findMissingKeys } from "../src/parity.ts";
import { locales } from "../src/locales.ts";

const catalogs = Object.fromEntries(
  locales.map((locale) => [
    locale,
    JSON.parse(
      readFileSync(
        new URL(`../messages/${locale}.json`, import.meta.url),
        "utf8",
      ),
    ) as unknown,
  ]),
);

const missing = findMissingKeys(catalogs);
for (const { key, missingFrom } of missing) {
  console.error(`Key "${key}" is missing from ${missingFrom}.json`);
}
if (missing.length > 0) process.exit(1);
console.log("Catalogs fr and en have the same keys.");
