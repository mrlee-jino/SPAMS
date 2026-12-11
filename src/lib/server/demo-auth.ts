import { timingSafeEqual } from "node:crypto";

export function validDemoToken(provided: string | null, expected: string | undefined) {
  if (!expected || expected.length < 32 || !provided) return false;
  const expectedBytes = Buffer.from(expected);
  const providedBytes = Buffer.from(provided);
  return (
    expectedBytes.length === providedBytes.length &&
    timingSafeEqual(expectedBytes, providedBytes)
  );
}

export function bearerToken(header: string | null) {
  const match = header?.match(/^Bearer ([^\s]+)$/i);
  return match?.[1] ?? null;
}
