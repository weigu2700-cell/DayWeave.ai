export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: unknown,
  ) {
    super(`API request failed: ${status}`);
    this.name = "ApiError";
  }
}

export function getRequestFailure(cause: unknown): { status: number; detail: unknown } | undefined {
  if (cause instanceof ApiError) return { status: cause.status, detail: cause.detail };
}
