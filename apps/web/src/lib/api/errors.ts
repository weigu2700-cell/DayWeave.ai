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

export function requestErrorMessage(cause: unknown): string {
  const error = getRequestFailure(cause);
  if (error) {
    if (typeof error.detail === "string") return error.detail;
    if (error.status === 422) return "时间或字段格式不正确，请检查输入。";
    if (error.status === 404) return "数据已不存在，请关闭并刷新页面。";
    return `操作失败（HTTP ${error.status}），请重试。`;
  }
  return "网络异常，无法确认是否保存。请刷新核对后再试。";
}
