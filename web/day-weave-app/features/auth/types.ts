export interface PublicUser {
  id: string;
  username: string;
  email: string;
}

export function isPublicUser(value: unknown): value is PublicUser {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }

  const { id, username, email } = value as Record<string, unknown>;
  return typeof id === "string" && typeof username === "string" && typeof email === "string";
}
