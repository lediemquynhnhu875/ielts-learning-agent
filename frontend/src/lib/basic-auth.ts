/** Tài khoản chung khi chia sẻ demo qua tunnel (HTTP Basic Auth). */
export const DEMO_USER = "nhom05";

/** So khớp header `Authorization: Basic ...` với mật khẩu; so độ dài cố định để không lộ qua thời gian phản hồi. */
export function isAuthorized(header: string | null, password: string): boolean {
  if (!header?.startsWith("Basic ")) return false;
  let decoded: string;
  try {
    decoded = atob(header.slice(6).trim());
  } catch {
    return false;
  }
  const expected = `${DEMO_USER}:${password}`;
  let diff = decoded.length ^ expected.length;
  for (let i = 0; i < expected.length; i++) diff |= (decoded.charCodeAt(i) || 0) ^ expected.charCodeAt(i);
  return diff === 0;
}
