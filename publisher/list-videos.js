/* ============================================================
 * 抖音内容管理页：列出全部视频卡片 v2（hover 取播放量、去重）
 * 用法: node scripts/list-videos.js [json] [screenshot.png]
 * ============================================================ */
'use strict';
const { chromium } = require('playwright-core');
const path = require('path');
const CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const USER_DATA_DIR = path.join(__dirname, '.browser-profile');
const MANAGE = 'https://creator.douyin.com/creator-micro/content/manage';
const sleep = ms => new Promise(r => setTimeout(r, ms));

const BTN_WORDS = ['编辑作品', '设置权限', '作品置顶', '删除作品', '确定', '取消', '复制链接', '数据分析', '设为公开', '设为私密', '暂无数据'];

function parseCard(txt) {
  const lines = txt.split('\n').map(l => l.trim()).filter(Boolean);
  const clean = lines.filter(l => !BTN_WORDS.some(w => l === w));
  const viewsM = txt.match(/([\d.]+)\s*万?\s*次播放/i) || txt.match(/([\d.]+)\s*万?\s*播放/i) || txt.match(/播放[：:\s]*([\d.]+)\s*万?/i);
  const timeM = txt.match(/发布于?\s*([^\n]+)/)
    || txt.match(/(20\d{2}年\d{1,2}月\d{1,2}日[^\n]*)/)
    || txt.match(/(\d+)\s*(天|小时|分钟)\s*前/)
    || txt.match(/(20\d{2}-\d{1,2}-\d{1,2}[^\n]*)/);
  const visM = txt.match(/(仅自己可见|已私密|私密|公开)/);
  const title = clean.find(l => l.length > 1 && !/播放|发布于|^[0-9:.]+$/.test(l)) || (clean[0] || '');
  return {
    title: title.slice(0, 60),
    views: viewsM ? viewsM[0] : null,
    time: timeM ? timeM[1].trim() : null,
    visibility: visM ? visM[1] : null,
    raw: txt.slice(0, 220)
  };
}

async function main() {
  const asJson = process.argv[2] === 'json';
  const shotPath = process.argv[3];
  const ctx = await chromium.launchPersistentContext(USER_DATA_DIR, {
    executablePath: CHROME_PATH, headless: false,
    args: ['--start-maximized', '--disable-blink-features=AutomationControlled']
  });
  const page = ctx.pages()[0] || await ctx.newPage();
  await page.setViewportSize({ width: 1500, height: 950 });
  try {
    await page.goto(MANAGE, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(5000);
    // 滚动加载全部
    let stable = 0, lastCount = -1;
    for (let i = 0; i < 80; i++) {
      await page.mouse.wheel(0, 900).catch(() => {});
      await sleep(600);
      const n = await page.locator('div[class*="video-card"]').count().catch(() => 0);
      if (n === lastCount) { stable++; if (stable >= 3) break; }
      else { stable = 0; lastCount = n; }
    }
    if (shotPath) {
      await page.screenshot({ path: shotPath }).catch(() => {});
      console.log('[截图已保存] ' + shotPath);
    }
    const cards = await page.locator('div[class*="video-card"]').all().catch(() => []);
    const seen = new Set();
    const items = [];
    for (const c of cards) {
      await c.hover().catch(() => {});
      await sleep(350);
      const txt = await c.innerText().catch(() => '');
      if (!txt) continue;
      const key = txt.split('\n').find(l => l.trim().length > 2) || txt.slice(0, 40);
      if (seen.has(key)) continue;
      seen.add(key);
      items.push(parseCard(txt));
    }
    if (asJson) {
      console.log(JSON.stringify({ count: items.length, items }, null, 2));
    } else {
      console.log('共 ' + items.length + ' 条视频：');
      items.forEach((it, i) => {
        console.log(`[${i + 1}] ${it.title}`);
        console.log(`    播放: ${it.views || '未知'} | 时间: ${it.time || '未知'} | 权限: ${it.visibility || '未知'}`);
      });
    }
  } catch (e) {
    console.log('❌ 异常: ' + e.message);
  }
  await sleep(1000);
  await ctx.close().catch(() => {});
}
main();
