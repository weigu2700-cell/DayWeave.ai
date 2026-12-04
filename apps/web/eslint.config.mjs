import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const sharedModules = ["./components", "./hooks", "./lib", "./providers", "./types"];
const features = ["./features/auth", "./features/calendar", "./features/chat", "./features/marketing", "./features/tasks"];

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // 函数声明与其它语句之间保留一个空行，提升可读性。
      "padding-line-between-statements": [
        "error",
        { blankLine: "always", prev: "function", next: "function" },
        { blankLine: "always", prev: "*", next: "function" },
        { blankLine: "always", prev: "function", next: "*" },
        // export function / export const 属于 export 语句，也需要与相邻声明分隔。
        { blankLine: "always", prev: "export", next: "export" },
      ],
    },
  },
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      "import/no-restricted-paths": ["error", {
        basePath: `${import.meta.dirname}/src`,
        zones: [
          { target: [...sharedModules, "./features"], from: "./app" },
          { target: sharedModules, from: "./features" },
          ...features.map((target) => ({
            target,
            from: features.filter((feature) => feature !== target),
            message: "由 App Router 组合不同业务，跨业务共用类型放在 types。",
          })),
          {
            target: [
              "./components",
              "./hooks",
              "./providers",
              "./features/**/{api,components,hooks,utils}/**/*",
              "./app/**/_components/**/*",
            ],
            from: ["./lib/api/server/**/*", "./features/**/server/**/*"],
            message: "客户端模块通过同源 BFF 访问服务端。",
          },
          {
            target: ["./features/**/{components,hooks,utils}/**/*", "./app/**/{page,layout,error}.tsx", "./app/**/_components/**/*"],
            from: "./lib/api/client.ts",
            message: "通过 Feature API 访问接口。",
          },
        ],
      }],
    },
  },
  {
    files: ["src/{app,components,features,hooks,lib,providers,types}/**/*.{ts,tsx}"],
    ignores: ["src/lib/api/client.ts", "src/lib/api/server/backend-fetch.ts"],
    rules: {
      "no-restricted-globals": ["error", { name: "fetch", message: "HTTP 请求通过浏览器传输层、后端传输层或服务端供应商模块发送。" }],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "types/api/generated.ts",
  ]),
]);

export default eslintConfig;
