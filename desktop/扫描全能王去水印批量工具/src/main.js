'use strict';

// 扫描全能王去水印 批量工具 v2.2 — 主进程
// 调用链与字段严格按 README-打包说明.md 的规格实现：
//   upload_file(octet-stream) -> tool_result.data.file_id
//   enhance_image(enhance_mode=10, output_mode=raw) -> 处理后的图片二进制
// IPC 通道严格按 preload.js / renderer.js 的契约实现。

const { app, BrowserWindow, ipcMain, dialog, shell, nativeImage } = require('electron');
const fs = require('fs');
const path = require('path');
const os = require('os');
const https = require('https');

const UPLOAD_URL = 'https://ai-tools.camscanner.com/v1/tools/upload_file/execute';
const ENHANCE_URL = 'https://ai-tools.camscanner.com/v1/tools/enhance_image/execute';
const ENHANCE_MODE = 10;
const MAX_BYTES = 40 * 1024 * 1024;
const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png']);

let win = null;
let stopRequested = false;
let busy = false;

/* ------------------------------------------------------------------ */
/* 推送通道：engine-log / engine-status / engine-progress / engine-ui   */
/* ------------------------------------------------------------------ */
function emit(channel, ...args) {
  if (win && !win.isDestroyed() && win.webContents) {
    win.webContents.send(channel, ...args);
  }
}
const log = (msg) => emit('engine-log', String(msg));
const setStatus = (text) => emit('engine-status', String(text));
const setProgress = (v) => emit('engine-progress', Math.max(0, Math.min(100, Number(v) || 0)));
const setUI = (enabled) => emit('engine-ui', !!enabled);

function createWindow() {
  win = new BrowserWindow({
    width: 820,
    height: 660,
    minWidth: 700,
    minHeight: 520,
    title: '扫描全能王去水印 批量工具 v2.2',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });
  win.setMenuBarVisibility(false);
  win.loadFile(path.join(__dirname, 'index.html'));
}

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

/* ------------------------------------------------------------------ */
/* 工具函数                                                            */
/* ------------------------------------------------------------------ */
const sleep = (ms) => new Promise((r) => setTimeout(r, Math.max(0, ms | 0)));

function defaultDirs() {
  const desktop = path.join(os.homedir(), 'Desktop');
  return {
    inputDir: desktop,
    outputDir: path.join(desktop, '水印图片_扫描全能王去水印')
  };
}

function extOf(name) {
  return path.extname(name).toLowerCase();
}

function collectImages(inputDir, recursive) {
  const out = [];
  const walk = (dir, depth) => {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch (e) {
      log(`⚠ 无法读取目录：${dir}（${e.message}）`);
      return;
    }
    for (const ent of entries) {
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) {
        if (recursive) walk(full, depth + 1);
      } else if (ent.isFile() && IMAGE_EXTS.has(extOf(ent.name))) {
        out.push(full);
      }
    }
  };
  walk(inputDir, 0);
  return out.sort((a, b) => a.localeCompare(b, 'zh-CN'));
}

function pickFileId(json) {
  if (!json || typeof json !== 'object') return null;
  const candidates = [
    json.tool_result && json.tool_result.data && json.tool_result.data.file_id,
    json.data && json.data.file_id,
    json.file_id,
    json.tool_result && json.tool_result.file_id
  ];
  return candidates.find((v) => typeof v === 'string' && v.length > 0) || null;
}

// 按 README：post() 封装 HTTPS 请求。不附加任何未在规格中声明的鉴权信息。
function post(url, body, contentType) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const req = https.request(
      {
        hostname: u.hostname,
        port: u.port || 443,
        path: u.pathname + u.search,
        method: 'POST',
        headers: {
          'Content-Type': contentType,
          'Content-Length': Buffer.byteLength(body),
          Accept: '*/*'
        },
        timeout: 120000
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const buf = Buffer.concat(chunks);
          if (res.statusCode === 429) {
            const err = new Error('429 限流');
            err.code = 429;
            err.retryAfter = Number(res.headers['retry-after']) || 0;
            return reject(err);
          }
          if (res.statusCode < 200 || res.statusCode >= 300) {
            const err = new Error(`HTTP ${res.statusCode}：${buf.toString('utf8').slice(0, 160)}`);
            err.code = res.statusCode;
            return reject(err);
          }
          resolve({ buf, headers: res.headers });
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error('请求超时（120 秒）')));
    req.on('error', reject);
    req.write(body);
    req.end();
  });
}

// 按 README：用 nativeImage.toBitmap() 比较原图与结果图像素，判断服务端是否原样返回。
function looksUnchanged(origBuf, resultBuf) {
  try {
    const a = nativeImage.createFromBuffer(origBuf);
    const b = nativeImage.createFromBuffer(resultBuf);
    if (a.isEmpty() || b.isEmpty()) return false;
    const sa = a.getSize(), sb = b.getSize();
    if (sa.width !== sb.width || sa.height !== sb.height) return false;
    const ba = a.toBitmap(), bb = b.toBitmap();
    if (ba.length !== bb.length) return false;
    return ba.equals(bb);
  } catch (e) {
    log(`⚠ 像素比较不可用，按「已处理」计（${e.message}）`);
    return false;
  }
}

function resultExt(buf, headers) {
  const ct = String((headers && headers['content-type']) || '').toLowerCase();
  if (ct.includes('png')) return '.png';
  if (ct.includes('jpeg') || ct.includes('jpg')) return '.jpg';
  if (buf.length > 8 && buf[0] === 0x89 && buf[1] === 0x50) return '.png';
  if (buf.length > 3 && buf[0] === 0xff && buf[1] === 0xd8) return '.jpg';
  return '.jpg';
}

/* ------------------------------------------------------------------ */
/* 单张处理                                                            */
/* ------------------------------------------------------------------ */
async function processOne(file, s, outNameOverride) {
  const stat = fs.statSync(file);
  if (stat.size > MAX_BYTES) {
    throw new Error(`超过 40MB 限制（${(stat.size / 1048576).toFixed(1)}MB）`);
  }
  const origBuf = fs.readFileSync(file);

  // 1) upload_file
  const up = await post(UPLOAD_URL, origBuf, 'application/octet-stream');
  let upJson;
  try {
    upJson = JSON.parse(up.buf.toString('utf8'));
  } catch (e) {
    throw new Error(`upload_file 返回不是 JSON：${up.buf.toString('utf8').slice(0, 160)}`);
  }
  const fileId = pickFileId(upJson);
  if (!fileId) throw new Error('upload_file 未返回 file_id');

  // 2) enhance_image(mode=10)
  const payload = JSON.stringify({ file_id: fileId, enhance_mode: ENHANCE_MODE, output_mode: 'raw' });
  const en = await post(ENHANCE_URL, payload, 'application/json');
  if (!en.buf || en.buf.length < 100) throw new Error('enhance_image 返回结果为空或过小');

  // 3) 校验：服务端原样返回则判为「未去除」
  if (s.verify && looksUnchanged(origBuf, en.buf)) {
    return { ok: false, reason: '未去除（云端原样返回）' };
  }

  // 4) 落盘
  const base = outNameOverride || path.basename(file, path.extname(file));
  const outPath = path.join(s.outputDir, base + resultExt(en.buf, en.headers));
  fs.writeFileSync(outPath, en.buf);
  return { ok: true, outPath };
}

async function runOneWithRetry(file, s, label, outNameOverride) {
  const maxAttempts = (Number(s.retries) || 0) + 1;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const r = await processOne(file, s, outNameOverride);
      if (!r.ok) return r;
      return r;
    } catch (e) {
      const is429 = e.code === 429;
      const wait = is429 ? Math.max(8000, (e.retryAfter || 0) * 1000, attempt * 6000)
                         : 2000 + attempt * 1500;
      log(`  ✘ ${label} 第 ${attempt}/${maxAttempts} 次失败：${e.message}`);
      if (is429) log(`  ⏳ 遇 429 限流，退避 ${(wait / 1000).toFixed(1)} 秒`);
      if (attempt < maxAttempts) await sleep(wait);
      else return { ok: false, reason: e.message };
    }
  }
  return { ok: false, reason: '未知错误' };
}

/* ------------------------------------------------------------------ */
/* IPC：invoke                                                         */
/* ------------------------------------------------------------------ */
ipcMain.handle('get-defaults', () => defaultDirs());

ipcMain.handle('choose-dir', async (_e, current) => {
  const r = await dialog.showOpenDialog(win, {
    properties: ['openDirectory', 'createDirectory'],
    defaultPath: current || undefined,
    title: '选择文件夹'
  });
  return r.canceled ? null : r.filePaths[0];
});

ipcMain.handle('open-dir', async (_e, p) => {
  if (!p) return '输出文件夹为空';
  fs.mkdirSync(p, { recursive: true });
  return shell.openPath(p);
});

/* ------------------------------------------------------------------ */
/* IPC：测试第一张 / 批量 / 停止                                        */
/* ------------------------------------------------------------------ */
function checkPaths(s) {
  if (!s.inputDir || !fs.existsSync(s.inputDir)) return '输入文件夹不存在';
  if (!s.outputDir) return '输出文件夹未设置';
  try { fs.mkdirSync(s.outputDir, { recursive: true }); }
  catch (e) { return `无法创建输出文件夹：${e.message}`; }
  return null;
}

ipcMain.on('test-first', async (_e, s) => {
  if (busy) return;
  const err = checkPaths(s);
  if (err) { log(`✘ ${err}`); setStatus(err); return; }
  const files = collectImages(s.inputDir, s.recursive);
  if (!files.length) { log('✘ 输入文件夹里没有 jpg / jpeg / png 图片'); setStatus('没有找到图片'); return; }
  busy = true; stopRequested = false; setUI(false);
  const f = files[0];
  log(`—— 测试第一张：${path.basename(f)} ——`);
  setStatus('正在测试第一张…'); setProgress(0);
  try {
    const r = await runOneWithRetry(f, s, '测试', '_测试预览_');
    if (r.ok) {
      log(`✔ 测试完成：${r.outPath}`);
      log('  请点「打开导出文件夹」查看效果，满意后再点「② 开始批量去水印」。');
      setStatus('测试完成，请查看输出文件夹');
    } else {
      log(`✘ 测试未成功：${r.reason}`);
      setStatus(`测试未成功：${r.reason}`);
    }
  } catch (e) {
    log(`✘ 测试异常：${e.message}`); setStatus('测试异常');
  } finally {
    setProgress(100); busy = false; setUI(true);
  }
});

ipcMain.on('start-batch', async (_e, s) => {
  if (busy) return;
  const err = checkPaths(s);
  if (err) { log(`✘ ${err}`); setStatus(err); return; }
  const files = collectImages(s.inputDir, s.recursive);
  if (!files.length) { log('✘ 输入文件夹里没有 jpg / jpeg / png 图片'); setStatus('没有找到图片'); return; }

  busy = true; stopRequested = false; setUI(false);
  const paceMs = Number(s.paceMs) || 1500;
  let done = 0, okCount = 0, failCount = 0, skipCount = 0;
  log(`—— 开始批量：共 ${files.length} 张，节奏「${s.paceLabel || paceMs + ' ms/张'}」，重试 ${s.retries} 次 ——`);
  setStatus(`批量处理中 0 / ${files.length}`);
  setProgress(0);

  for (let i = 0; i < files.length; i++) {
    if (stopRequested) { log('■ 已收到停止指令，当前张结束后退出。'); break; }
    const file = files[i];
    const base = path.basename(file, path.extname(file));
    const label = `[${i + 1}/${files.length}] ${path.basename(file)}`;

    if (!s.overwrite) {
      const exists = ['.jpg', '.jpeg', '.png'].some((x) => fs.existsSync(path.join(s.outputDir, base + x)));
      if (exists) {
        log(`${label} ⏭ 已存在结果，跳过`);
        skipCount++; done++;
        setProgress((done / files.length) * 100);
        setStatus(`批量处理中 ${done} / ${files.length}`);
        continue;
      }
    }

    log(`${label} → 上传中…`);
    const r = await runOneWithRetry(file, s, label, null);
    if (r.ok) { log(`${label} ✔ 已保存：${path.basename(r.outPath)}`); okCount++; }
    else { log(`${label} ✘ ${r.reason}`); failCount++; }
    done++;
    setProgress((done / files.length) * 100);
    setStatus(`批量处理中 ${done} / ${files.length}`);
    if (i < files.length - 1 && !stopRequested) await sleep(paceMs);
  }

  log(`—— 批量结束：成功 ${okCount} / 失败 ${failCount} / 跳过 ${skipCount} / 共 ${files.length} ——`);
  setStatus(`完成：成功 ${okCount}，失败 ${failCount}，跳过 ${skipCount}`);
  setProgress(100);
  busy = false; stopRequested = false; setUI(true);
});

ipcMain.on('stop-batch', () => {
  if (!busy) return;
  stopRequested = true;
  log('■ 停止请求已收到，当前图片处理完后退出…');
  setStatus('正在停止…');
});
