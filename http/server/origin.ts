// Browsers serialize Origin as scheme + host + optional port, without a trailing slash.
export function checkWriteOrigin(origin: string | null, configured: string | undefined): 403 | 500 | null {
  if (!configured) return 500;
  let expected: URL;
  try {
    expected = new URL(configured);
  } catch {
    return 500;
  }
  if (!["http:", "https:"].includes(expected.protocol) || expected.username || expected.password ||
      expected.pathname !== "/" || expected.search || expected.hash) return 500;
  return origin === expected.origin ? null : 403;
}
