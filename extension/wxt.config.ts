import { defineConfig } from "wxt";

export default defineConfig({
  modules: ["@wxt-dev/module-react"],
  manifest: {
    name: "Job Hunter - 应届生求职助手",
    description: "AI驱动的求职自动化助手 — 自动投递、智能回复、面试管理",
    version: "0.1.0",
    permissions: [
      "storage",
      "tabs",
      "webRequest",
      "cookies",
      "scripting",
      "notifications",
      "alarms",
    ],
    host_permissions: [
      "*://*.zhipin.com/*",
      "*://*.zhaopin.com/*",
      "*://*.51job.com/*",
      "*://*.lagou.com/*",
      "*://*.shixiseng.com/*",
      "*://localhost/*",
    ],
    action: {
      default_popup: "entrypoints/popup/index.html",
      default_title: "Job Hunter",
      default_icon: {
        "16": "icons/icon.svg",
        "48": "icons/icon.svg",
        "128": "icons/icon.svg",
      },
    },
    background: {
      service_worker: "entrypoints/background.ts",
    },
    content_scripts: [
      {
        matches: [
          "*://*.zhipin.com/*",
          "*://*.zhaopin.com/*",
          "*://*.51job.com/*",
          "*://*.lagou.com/*",
          "*://*.shixiseng.com/*",
        ],
        js: ["entrypoints/content.ts"],
        run_at: "document_idle",
      },
    ],
  },
});
