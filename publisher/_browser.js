/* 浏览器可执行文件解析 —— 跨平台 + 可用环境变量覆盖
 *
 * 优先级：
 *   1. 环境变量 CHROME_PATH
 *   2. 各平台常见 Chrome / Edge 安装位置
 *   3. undefined（交给 playwright 自带的浏览器，需 `npx playwright install chromium`）
 *
 * 原因：原先各脚本写死 'C:/Program Files/Google/Chrome/Application/chrome.exe'，
 * 换一台机器（macOS / Linux / 非默认安装路径）就会直接启动失败。
 */
'use strict';
const fs = require('fs');
const path = require('path');

function candidates() {
  if (process.platform === 'win32') {
    const roots = [
      process.env.PROGRAMFILES,
      process.env['PROGRAMFILES(X86)'],
      process.env.LOCALAPPDATA,
    ].filter(Boolean);
    const rel = [
      'Google/Chrome/Application/chrome.exe',
      'Microsoft/Edge/Application/msedge.exe',
    ];
    const out = [];
    for (const root of roots) {
      for (const r of rel) out.push(path.join(root, r));
    }
    return out;
  }
  if (process.platform === 'darwin') {
    return [
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    ];
  }
  return [
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
  ];
}

function resolveChrome() {
  const env = process.env.CHROME_PATH;
  if (env) {
    if (fs.existsSync(env)) return env;
    console.warn('[browser] CHROME_PATH 不存在，已忽略: ' + env);
  }
  for (const p of candidates()) {
    if (fs.existsSync(p)) return p;
  }
  return undefined;
}

const CHROME_PATH = resolveChrome();

module.exports = { CHROME_PATH, resolveChrome };
