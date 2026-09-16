'use strict';
/* ============================================================
 * BGM 选曲模块（抖音 App 内置音乐库）
 * - 从 assets/bgm_pool.json 循环取歌（状态存 assets/bgm_pool_state.json）
 * - 进入发布页后尝试在抖音内「选择音乐」并搜曲选中
 * - 全程防御式：任何一步失败都只打印提示、绝不阻塞发布流程
 * - 关键不变量：无论选曲成功与否，退出前必须关闭音乐面板，
 *   否则 Douyin 的 side-sheet mask 会挡住后续「描述输入/发布」点击。
 * ============================================================ */
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const POOL = path.join(ROOT, 'assets', 'bgm_pool.json');
const STATE = path.join(ROOT, 'assets', 'bgm_pool_state.json');
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function waitFor(pred, timeout = 8000, interval = 500) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    try { if (await pred()) return true; } catch (e) {}
    await sleep(interval);
  }
  return false;
}

// 依次尝试多个候选选择器/文本（force click 绕过可见性检查，点到了就返回）
async function tryClick(page, candidates) {
  for (const c of candidates) {
    try {
      const loc = (typeof c === 'string') ? page.locator(c) : c;
      await loc.first().click({ force: true, timeout: 2500 }).catch(() => {});
      return true;
    } catch (e) {}
  }
  return false;
}

// 兜底：evaluate 找含指定文本的元素，点击它的直接父容器（.text-JK4gL5 → 父 .preview-button-r8SQPD）
// 注意：page.evaluate 返回的 DOM 元素会被序列化，click 必须在 evaluate 内执行
async function clickByText(page, text) {
  return page.evaluate((t) => {
    function findOwnText(el) {
      return Array.from(el.childNodes)
        .filter(n => n.nodeType === 3 && n.textContent.trim() === t)
        .length > 0;
    }
    const all = Array.from(document.querySelectorAll('*'));
    for (const el of all) {
      if (findOwnText(el)) {
        const parent = el.parentElement;
        if (parent && parent !== document.body) { parent.click(); return true; }
        el.click();
        return true;
      }
    }
    return false;
  }, text);
}

async function searchInputVisible(page) {
  const inp = page.locator(
    'input[placeholder*="搜索"], input[placeholder*="歌曲"], input[placeholder*="音乐"], input[type="search"]'
  ).first();
  if (await inp.isVisible().catch(() => false)) return true;
  const sel = page.locator('text=选择音乐').first();
  return await sel.isVisible().catch(() => false);
}

// debug 版探测：逐步打印搜索框/选择音乐可见性
async function probePanel(page, label) {
  for (let i = 0; i < 12; i++) {
    const inp = page.locator('input[placeholder*="搜索"], input[placeholder*="歌曲"], input[placeholder*="音乐"], input[type="search"]').first();
    const iv = await inp.isVisible().catch(() => false);
    const sel = page.locator('text=选择音乐').first();
    const sv = await sel.isVisible().catch(() => false);
    if (i === 0 || iv || sv) console.log(`  [${label} +${i * 500}ms] 搜索框:${iv} 选择音乐:${sv}`);
    if (iv || sv) return true;
    await sleep(500);
  }
  console.log(`  [${label}] 未探测到面板信号`);
  return false;
}

// 打开「添加音乐」面板（多层策略）
async function openPanel(page) {
  const candidates = [
    '.preview-button-r8SQPD',
    '.preview-button-r8SQPD >> text=添加音乐',
    '.text-JK4gL5',
    'text=添加音乐',
    'button:text-is("添加音乐")',
    'button:text-is("选择音乐")',
    '[class*="music" i]',
  ];
  let panelReady = await probePanel(page, '点击前');
  if (!panelReady) {
    await tryClick(page, candidates);
    console.log('  策略A 已点击，等待面板…');
    await sleep(5000);
    panelReady = await probePanel(page, '策略A后');
  }
  if (!panelReady) {
    await clickByText(page, '添加音乐').catch(() => false);
    console.log('  策略B 已点击，等待面板…');
    await sleep(5000);
    panelReady = await probePanel(page, '策略B后');
  }
  return panelReady;
}

// 在已打开的面板里输入搜索词（focus + 键盘输入，比 fill 更抗动画/遮挡）
async function typeSearch(page, keyword) {
  const cands = [
    'input[placeholder*="搜索"]',
    'input[placeholder*="歌曲"]',
    'input[placeholder*="音乐"]',
    'input[type="search"]'
  ];
  let focused = false;
  for (const c of cands) {
    try {
      const loc = page.locator(c).first();
      if (await loc.isVisible({ timeout: 1500 }).catch(() => false)) {
        await loc.click({ timeout: 3000 }).catch(() => {});
        focused = true;
        break;
      }
    } catch (e) {}
  }
  if (!focused) {
    focused = await page.evaluate(() => {
      const inp = Array.from(document.querySelectorAll('input')).find(i => {
        const ph = (i.placeholder || '').toLowerCase();
        const okPh = ph.includes('搜索') || ph.includes('歌曲') || ph.includes('音乐') || i.type === 'search';
        if (!okPh || i.disabled) return false;
        const r = i.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && getComputedStyle(i).visibility !== 'hidden';
      });
      if (inp) { inp.focus(); return true; }
      return false;
    });
  }
  if (!focused) { console.log('  ⚠ 未找到可聚焦的搜索框'); return false; }
  await page.keyboard.press('Control+A').catch(() => {});
  await page.keyboard.press('Delete').catch(() => {});
  await sleep(300);
  await page.keyboard.type(keyword, { delay: 50 }).catch(() => {});
  await sleep(800);
  await page.keyboard.press('Enter').catch(() => {});
  await sleep(2000);
  return true;
}

// 在结果中点击匹配「歌名+歌手」的最内层可点击元素
async function matchAndClick(page, song) {
  return waitFor(async () => {
    return page.evaluate(({ title, artist }) => {
      const all = Array.from(document.querySelectorAll('*'));
      let best = null, bestLen = Infinity;
      for (const el of all) {
        const t = (el.textContent || '').trim();
        if (t.includes(title) && t.includes(artist) && t.length < 300) {
          if (t.length < bestLen) { bestLen = t.length; best = el; }
        }
      }
      if (!best) return false;
      let cur = best, depth = 0;
      while (cur && cur !== document.body && depth < 6) {
        const cs = getComputedStyle(cur);
        if (cs.cursor === 'pointer' || cur.tagName === 'BUTTON' ||
            cur.getAttribute('role') === 'button' || typeof cur.onclick === 'function') {
          cur.click(); return true;
        }
        cur = cur.parentElement; depth++;
      }
      best.click(); return true;
    }, { title: song.title, artist: song.artist });
  }, 15000, 600);
}

// 关闭音乐面板（无论选曲成败都必须调用，防止 mask 挡住后续操作）
async function closePanel(page) {
  for (let attempt = 0; attempt < 3; attempt++) {
    if (!(await searchInputVisible(page))) return true;
    await tryClick(page, [
      'button[aria-label="关闭"]',
      '.semi-sidesheet-close',
      '.semi-icon-close',
      'button:text-is("完成")',
      'button:text-is("确定")',
      'button:text-is("使用")',
      'button:text-is("添加")',
      'text=完成'
    ]);
    await tryClick(page, ['.semi-sidesheet-mask', '[class*="mask" i]']);
    await page.keyboard.press('Escape').catch(() => {});
    await sleep(1500);
  }
  return !(await searchInputVisible(page));
}

// 从曲库取下一首（循环）并持久化游标
function pickSong() {
  if (!fs.existsSync(POOL)) return null;
  let pool;
  try { pool = JSON.parse(fs.readFileSync(POOL, 'utf-8')); } catch (e) { return null; }
  const songs = pool.songs || [];
  if (!songs.length) return null;
  let next = 0;
  if (fs.existsSync(STATE)) {
    try { next = JSON.parse(fs.readFileSync(STATE, 'utf-8')).next || 0; } catch (e) {}
  }
  const song = songs[next % songs.length];
  const newNext = (next + 1) % songs.length;
  try { fs.writeFileSync(STATE, JSON.stringify({ next: newNext, last: `${song.title} - ${song.artist}` }, 'utf-8')); } catch (e) {}
  return song;
}

async function selectBgm(page) {
  const song = pickSong();
  if (!song) {
    console.log('⚠ 未找到 BGM 曲库（assets/bgm_pool.json），跳过选曲');
    return false;
  }
  console.log(`\n🎵 BGM 计划使用：${song.title} - ${song.artist}（搜索词：${song.keyword}）`);

  try {
    const panelReady = await openPanel(page);
    if (!panelReady) {
      console.log('⚠ 音乐面板未能自动打开（Web 端可能不支持选曲），请去抖音 App 给视频手动添加音乐：' + song.keyword);
      return false;
    }
    console.log('✓ 音乐面板已打开');

    const typed = await typeSearch(page, song.keyword);
    let selected = false;
    if (typed) {
      selected = await matchAndClick(page, song);
    }
    if (!selected) {
      console.log('⚠ 未找到匹配歌曲，请去抖音 App 给视频手动添加音乐：' + song.keyword);
    } else {
      console.log('✓ 已在抖音内选中音乐：' + song.title);
    }

    // 无论如何都要关掉面板
    const closed = await closePanel(page);
    console.log(closed ? '✓ 音乐面板已关闭' : '⚠ 音乐面板未能自动关闭（不影响发布，但请手动确认）');
    return true;
  } catch (e) {
    console.log('⚠ 自动选曲异常（' + e.message + '），请去抖音 App 给视频手动添加音乐：' + song.keyword);
    try { await closePanel(page); } catch (_) {}
    return false;
  }
}

module.exports = { selectBgm, pickSong };
