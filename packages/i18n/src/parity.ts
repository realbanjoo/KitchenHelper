export type Catalogs = Record<string, unknown>;

export interface MissingKey {
  key: string;
  missingFrom: string;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function collectKeys(value: unknown, prefix: string, keys: Set<string>) {
  if (!isObject(value)) {
    if (prefix) keys.add(prefix);
    return;
  }
  for (const [name, child] of Object.entries(value)) {
    collectKeys(child, prefix ? `${prefix}.${name}` : name, keys);
  }
}

/** Lists every dotted key that exists in one catalog but not in another. */
export function findMissingKeys(catalogs: Catalogs): MissingKey[] {
  const keysByCatalog = new Map<string, Set<string>>();
  for (const [name, catalog] of Object.entries(catalogs)) {
    const keys = new Set<string>();
    collectKeys(catalog, "", keys);
    keysByCatalog.set(name, keys);
  }
  const allKeys = new Set<string>();
  for (const keys of keysByCatalog.values()) {
    for (const key of keys) allKeys.add(key);
  }
  const missing: MissingKey[] = [];
  for (const [name, keys] of keysByCatalog) {
    for (const key of [...allKeys].sort()) {
      if (!keys.has(key)) missing.push({ key, missingFrom: name });
    }
  }
  return missing;
}
