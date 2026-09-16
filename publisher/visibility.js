/* visibility.js — 发布前确保可见性为「公开」（防御式，失败仅告警不阻塞）
 *
 * 背景：该抖音账号默认发布可见性为「私密」，导致历史重发视频全部不可见。
 * 在点击「发布」前调用 ensurePublic(page) 显式把可见性设为「公开」。
 *
 * 兼容两种 UI：
 *  A) 设置权限弹窗 / 发布页的 radio 形式：<label class="radio-d4zkru" data-checked="false">公开</label>
 *  B) 发布页「谁可以看」下拉：点开下拉 → 点「公开」
 */
'use strict';
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function ensurePublic(page) {
  const log = (...a) => console.log('[可见性]', ...a);
  let done = false;

  // 模式A：radio 形式 label.radio-d4zkru
  try {
    const lbl = page.locator('label.radio-d4zkru', { hasText: '公开' }).first();
    if (await lbl.isVisible().catch(() => false)) {
      const c = await lbl.getAttribute('data-checked').catch(() => null);
      if (c !== 'true') { await lbl.click({ force: true }).catch(() => {}); await sleep(700); }
      const c2 = await lbl.getAttribute('data-checked').catch(() => null);
      if (c2 === 'true') { log('已设为公开（radio）'); done = true; }
      else log('⚠ radio 点击后仍未确认选中');
    }
  } catch (e) { log('radio 模式异常:', e.message); }
  if (done) return true;

  // 模式B：发布页「谁可以看」下拉
  try {
    const dds = await page.locator('text=谁可以看').all();
    for (const dd of dds) {
      if (await dd.isVisible().catch(() => false)) {
        await dd.click().catch(() => {});
        await sleep(500);
        const pub = page.locator('text=公开').last();
        await pub.click({ force: true }).catch(() => {});
        await sleep(500);
        await page.mouse.click(5, 5).catch(() => {}); // 关闭下拉
        log('已尝试通过「谁可以看」下拉设为公开');
        done = true;
        break;
      }
    }
  } catch (e) { log('下拉模式异常:', e.message); }

  if (!done) log('⚠ 未找到可见性控件，发布后请手动确认是否为公开');
  return done;
}

module.exports = { ensurePublic };
