import "server-only";

/**
 * 聊天入口仅在本地开发环境开放，与后端 Agent 写入开关保持一致。
 * 后端未配置模型网关时接口会返回 503，由前端按普通请求失败处理。
 */
export function canUseChat() {
  return process.env.NODE_ENV === "development";
}
