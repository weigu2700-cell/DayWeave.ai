import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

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
        basePath: import.meta.dirname,
        zones: [
          { target: ["./presentation", "./app/**/{page,layout}.tsx"], from: "./http", message: "通过 data-access 访问接口。" },
          { target: "./presentation", from: "./app" },
          { target: "./data-access", from: ["./presentation", "./app"] },
          { target: "./http", from: ["./data-access", "./presentation", "./app"] },
        ],
      }],
    },
  },
  {
    files: ["presentation/**/*.{ts,tsx}", "app/**/{page,layout}.tsx", "data-access/**/*.ts"],
    rules: {
      "no-restricted-globals": ["error", { name: "fetch", message: "HTTP 请求由 http 层发送。" }],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
