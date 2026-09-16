/* ============================================================
 * 抖音内容管理页：按标题关键词定位视频卡片，读取播放量
 * 用法: node scripts/check-views.js <关键词> [输出JSON?]
 *   - 关键词: 如 "复印机怎么选" 或 "佳能iRC3322L全中"
 *   - 输出: 打印匹配卡片的标题、发布时间、播放量文本
 * ============================================================ */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');
const MANAGE = 'https://creator.douyin.com/creator-micro/content/manage';
const sleep = ms => new Promise(r => setTimeout(r, ms));

function parseViews(text) {
  // 常见格式: "11次播放" / "1.2万次播放" / "播放 1234" / "0播放"
  const m = text.match(/([\d.]+)\s*万?\s*次播放/i) || text.match(/播放[：:\s]*([\d.]+)\s*万?/i);
  if (!m) return null;
  let n = parseFloat(m[1]);
  if (/万/.test(m[0]) && !/万/.test(m[1])) n = n * 10000;
  return n;
}

async function main() {
  const rawKw = (process.argv[2] || '佳能iRC3322L全中').trim();
  const keywords = rawKw.includes('|') ? rawKw.split('|').map(s => s.trim()).filter(Boolean) : [rawKw];
  const asJson = process.argv[3] === 'json';
  const ctx = await chromium.launchPersistentContext(USER_DATA_DIR, {
    executablePath: CHROME_PATH, headless: false,
    args: ['--start-maximized', '--disable-blink-features=AutomationControlled']
  });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.setViewportSize({ width: 1500, height: 950 });
  const result = { keyword: keywords.join('|'), found: false, title: null, publishedAt: null, viewsText: null, views: null };
  try {
    await page.goto(MANAGE, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(4000);
    for (let i = 0; i < 20; i++) { await page.mouse.wheel(0, 600).catch(() => {}); await sleep(600); }

    let target = null;
    for (let i = 0; i < 25; i++) {
      const cards = await page.locator('div[class*="video-card"]').all().catch(() => []);
      for (const c of cards) {
        const txt = await c.innerText().catch(() => '');
        if (keywords.every(k => txt.includes(k)) && txt.length < 800) { target = { c, txt }; break; }
      }
      if (target) break;
      await page.mouse.wheel(0, 600).catch(() => {});
      await sleep(900);
    }
    if (!target) {
      console.log(asJson ? JSON.stringify({ ...result, error: '未找到匹配卡片' }) : '⚠ 未找到匹配「' + keywords.join('|') + '」的卡片');
      await ctx.close().catch(() => {});
      process.exit(0);
    }
    let txt = target.txt;
    try { await target.c.hover(); await sleep(700); const ht = await target.c.innerText(); if (ht && ht.length >= txt.length) txt = ht; } catch (e) {}
    result.found = true;
    result.title = (txt.split('\n').find(l => keywords.some(k => l.includes(k))) || txt.split('\n')[0] || '').trim().slice(0, 60);
    const viewsMatch = txt.match(/([\d.]+)\s*万?\s*次播放/i) || txt.match(/播放[：:\s]*([\d.]+)\s*万?/i);
    result.viewsText = viewsMatch ? viewsMatch[0] : (txt.match(/(\d+)\s*播放/) ? txt.match(/(\d+)\s*播放/)[0] : null);
    result.views = parseViews(txt);
    if (asJson) console.log(JSON.stringify(result, null, 2));
    else {
      console.log('✓ 找到视频: ' + result.title);
      console.log('  播放量文本: ' + (result.viewsText || '未知'));
      console.log('  播放量(数值): ' + (result.views === null ? '解析失败' : result.views));
    }
  } catch (e) {
    console.log(asJson ? JSON.stringify({ ...result, error: e.message }) : '❌ 异常: ' + e.message);
  }
  await sleep(2000);
  await ctx.close().catch(() => {});
}
main();
