/**
 * main.tsx - React 入口文件
 * 将 App 组件挂载到 popup 页面的 #app 容器中
 */
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";

const rootEl = document.getElementById("app");
if (!rootEl) {
  throw new Error("找不到 #app 挂载点");
}

ReactDOM.createRoot(rootEl).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
