/** 后端已返回 HTTP 错误时，保留状态和原始响应，供各客户端自行呈现。 */
export class ApiClientError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: unknown,
  ) {
    super(`API request failed: ${status}`);
    this.name = "ApiClientError";
  }
}
