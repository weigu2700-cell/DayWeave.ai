import "server-only";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function parseLoginResponse(data: unknown) {
  if (!isRecord(data)) throw new Error("Invalid login response");

  const { access_token, token_type, expires_at, user } = data;
  if (
    typeof access_token !== "string" ||
    access_token.length !== 43 ||
    !/^[A-Za-z0-9_-]+$/.test(access_token) ||
    token_type !== "bearer"
  ) {
    throw new Error("Invalid session token");
  }

  const expires = typeof expires_at === "string" ? Date.parse(expires_at) : NaN;
  if (typeof expires_at !== "string" || !Number.isFinite(expires) || expires <= Date.now()) {
    throw new Error("Invalid session expiration");
  }

  if (
    !isRecord(user) ||
    typeof user.id !== "string" ||
    typeof user.username !== "string" ||
    typeof user.email !== "string"
  ) {
    throw new Error("Invalid user information");
  }

  return {
    accessToken: access_token,
    expiresAt: expires_at,
    publicUser: { id: user.id, username: user.username, email: user.email },
  };
}
