'use strict';
const { app, BrowserWindow, ipcMain, dialog, shell, nativeImage } = require('electron');
const https = require('https');
const http = require('http');
const { URL } = require('url');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

// 三个接入点指向同一个官方服务：主域名 + 该域名自身解析出的两个 AWS 节点 IP。
// 注意：它们不是三家独立服务。单个 IP 不通时可改走其它 IP；但服务整体限流/故障时三个接入点会同时受影响。
// 用 IP 直连时必须带 SNI(servername) 和 Host 头为官方域名，证书校验与服务端路由才正确。
const API_HOST = 'ai-tools.camscanner.com';
const LINES = [
  { name: '主线路·官方域名', host: API_HOST, servername: API_HOST },
  { name: '备用线路A·官方节点', host: '161.189.200.14', servername: API_HOST },
  { name: '备用线路B·官方节点', host: '68.79.12.235', servername: API_HOST },
];
let activeLine = 0; // 当前首选线路：一旦某条成功就粘住它，避免每张图都重试故障线路
const UPLOAD_PATH = '/v1/tools/upload_file/execute';
const ENHANCE_PATH = '/v1/tools/enhance_image/execute';
const DOWNLOAD_PATH = '/v1/tools/download_file/execute?response_mode=raw';
const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png']);

let win = null;
let running = false;
let stopFlag = false;
let currentSettings = {};

function log(msg) {
  if (win && !win.isDestroyed()) win.webContents.send('engine-log', msg);
}
function status(text) {
  if (win && !win.isDestroyed()) win.webContents.send('engine-status', text);
}
function progress(v) {
  if (win && !win.isDestroyed()) win.webContents.send('engine-progress', v);
}
function uiEnabled(on) {
  if (win && !win.isDestroyed()) win.webContents.send('engine-ui', on);
}

function createWindow() {
  win = new BrowserWindow({
    width: 780, height: 660, minWidth: 720, minHeight: 600,
    title: '扫描全能王去水印 _批量工具 v2.7',
    icon: path.join(__dirname, '..', 'build', 'icon.ico'),
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false }
  });
  win.setMenu(null);
  win.loadFile(path.join(__dirname, 'index.html'));
}

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
});
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });

// ---------- HTTP ----------
function post(pathname, body, contentType, timeoutMs, lineIndex) {
  return new Promise((resolve, reject) => {
    const data = Buffer.isBuffer(body) ? body : Buffer.from(typeof body === 'string' ? body : JSON.stringify(body), 'utf8');
    const line = LINES[lineIndex == null ? activeLine : lineIndex];
    const req = https.request({
      hostname: line.host,
      port: 443,
      path: pathname,
      method: 'POST',
      servername: line.servername,
      headers: {
        'Content-Type': contentType,
        'Content-Length': data.length,
        'Host': API_HOST,
        'User-Agent': 'Mozilla/5.0 (WatermarkBatchTool/2.5)'
      }
    }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks) }));
    });
    req.setTimeout(timeoutMs || 120000, () => req.destroy(new Error('请求超时')));
    req.on('error', reject);
    req.write(data);
    req.end();
  });
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------- 通用 HTTP 请求（支持 http/https、重定向、自定义 header）----------
function requestUrl(url, opts) {
  return new Promise((resolve, reject) => {
    let u;
    try { u = new URL(url); } catch (e) { return reject(new Error('接口地址格式错误：' + url)); }
    if (!['http:', 'https:'].includes(u.protocol)) return reject(new Error('仅支持 http/https 接口'));
    const lib = u.protocol === 'https:' ? https : http;
    const data = opts.body != null ? (Buffer.isBuffer(opts.body) ? opts.body : Buffer.from(String(opts.body), 'utf8')) : null;
    const headers = Object.assign({}, opts.headers || {});
    if (data && !headers['Content-Length']) headers['Content-Length'] = data.length;
    if (!headers['User-Agent']) headers['User-Agent'] = 'Mozilla/5.0 (WatermarkBatchTool/2.5)';
    const req = lib.request({
      hostname: u.hostname, port: u.port || undefined, path: u.pathname + u.search,
      method: opts.method || 'POST', headers, rejectUnauthorized: opts.rejectUnauthorized !== false
    }, res => {
      // 跟随重定向（最多 5 次）
      if ([301, 302, 303, 307, 308].includes(res.statusCode) && res.headers.location) {
        res.resume();
        if ((opts._redirects || 0) >= 5) return reject(new Error('重定向次数过多'));
        const next = new URL(res.headers.location, url).toString();
        return requestUrl(next, Object.assign({}, opts, { _redirects: (opts._redirects || 0) + 1 })).then(resolve, reject);
      }
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks) }));
    });
    req.setTimeout(opts.timeout || 120000, () => req.destroy(new Error('请求超时')));
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

// 从 JSON 里按点分路径取值，如 "data.image_url"
function getByPath(obj, p) {
  if (!p) return obj;
  return String(p).split('.').reduce((o, k) => (o && o[k] != null) ? o[k] : undefined, obj);
}

// multipart/form-data 构造（单文件字段 + 若干文本字段）
function buildMultipart(fields, fileField, fileName, fileBuf) {
  const boundary = '----WMB' + crypto.randomBytes(12).toString('hex');
  const parts = [];
  for (const [k, v] of Object.entries(fields || {})) {
    parts.push(Buffer.from('--' + boundary + '\r\nContent-Disposition: form-data; name="' + k + '"\r\n\r\n' + String(v) + '\r\n'));
  }
  parts.push(Buffer.from('--' + boundary + '\r\nContent-Disposition: form-data; name="' + fileField + '"; filename="' + fileName + '"\r\nContent-Type: application/octet-stream\r\n\r\n'));
  parts.push(fileBuf);
  parts.push(Buffer.from('\r\n--' + boundary + '--\r\n'));
  return { body: Buffer.concat(parts), contentType: 'multipart/form-data; boundary=' + boundary };
}

function sniffExt(buf) {
  if (buf.length > 2 && buf[0] === 0xff && buf[1] === 0xd8) return '.jpg';
  if (buf.length > 8 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) return '.png';
  return '';
}

class LineError extends Error {
  constructor(msg, kind) { super(msg); this.kind = kind || 'network'; } // kind: network / 429 / fatal
}

async function uploadFile(filePath, lineIndex) {
  const buf = fs.readFileSync(filePath);
  if (buf.length > 40 * 1024 * 1024) throw new LineError('文件超过 40MB 限制', 'fatal');
  const r = await post(UPLOAD_PATH, buf, 'application/octet-stream', 90000, lineIndex);
  if (r.status === 429) throw new LineError('429 限流', '429');
  if (r.status !== 200) throw new LineError('上传失败 HTTP ' + r.status, 'network');
  let j;
  try { j = JSON.parse(r.body.toString('utf8')); } catch (e) { throw new LineError('上传返回异常', 'network'); }
  const fid = j && j.tool_result && j.tool_result.data && j.tool_result.data.file_id;
  if (!fid) throw new LineError('上传未返回 file_id', 'network');
  return fid;
}

// 直出模式：enhance 直接返回图片二进制
async function enhanceRaw(fid, lineIndex) {
  const r = await post(ENHANCE_PATH, { file_id: fid, enhance_mode: 10, output_mode: 'raw' }, 'application/json', 180000, lineIndex);
  if (r.status === 429) throw new LineError('429 限流', '429');
  if (r.status !== 200) throw new LineError('去水印失败 HTTP ' + r.status, 'network');
  const ct = String(r.headers['content-type'] || '').toLowerCase();
  if (ct.includes('json') || !sniffExt(r.body)) throw new LineError('去水印返回异常：' + r.body.toString('utf8').slice(0, 120), 'network');
  return r.body;
}

// 文件模式：enhance 返回输出 file_id，再单独下载图片。
// 这是官方同一引擎的另一条调用链路，直出链路降级时可作为替代。
async function enhanceToFile(fid, lineIndex) {
  const r = await post(ENHANCE_PATH, { file_id: fid, enhance_mode: 10, output_mode: 'file_id' }, 'application/json', 180000, lineIndex);
  if (r.status === 429) throw new LineError('429 限流', '429');
  if (r.status !== 200) throw new LineError('去水印失败 HTTP ' + r.status, 'network');
  let j;
  try { j = JSON.parse(r.body.toString('utf8')); } catch (e) { throw new LineError('去水印返回异常', 'network'); }
  const outFid = j && j.tool_result && j.tool_result.data && j.tool_result.data.file_id;
  if (!outFid) throw new LineError('未返回输出 file_id', 'network');
  const d = await post(DOWNLOAD_PATH, { file_id: outFid }, 'application/json', 180000, lineIndex);
  if (d.status === 429) throw new LineError('429 限流', '429');
  if (d.status !== 200) throw new LineError('下载结果失败 HTTP ' + d.status, 'network');
  if (!sniffExt(d.body)) throw new LineError('下载的不是图片', 'network');
  return d.body;
}

// 在单条线路上完成 上传→去水印 的完整闭环（同一张图的两步必须走同一线路，file_id 才有意义）
// mode: 'raw' 直出模式 / 'file' 文件模式
async function runViaLine(filePath, lineIndex, mode) {
  const fid = await uploadFile(filePath, lineIndex);
  if (mode === 'file') return await enhanceToFile(fid, lineIndex);
  return await enhanceRaw(fid, lineIndex);
}

// 优先用上次成功的线路，失败则依次切其它线路。
// 在单条线路内部会尝试两种调用模式（直出/文件），一种失败自动试另一种——
// 这是同一个官方引擎的两条调用链路，某条临时降级时可互相顶上。
// 全部失败时抛最后一个错误，交给 processOne 的退避重试处理。
async function fetchWithFailover(filePath, mode) {
  const order = [activeLine, ...LINES.map((_, i) => i).filter((i) => i !== activeLine)];
  const modes = mode === 'file' ? ['file', 'raw'] : mode === 'raw' ? ['raw', 'file'] : ['raw', 'file'];
  let lastErr = null;
  for (const idx of order) {
    if (stopFlag) throw new Error('已停止');
    for (const m of modes) {
      try {
        const data = await runViaLine(filePath, idx, m);
        if (idx !== activeLine) {
          log('  [线路切换] ' + LINES[activeLine].name + ' → ' + LINES[idx].name + '（已恢复，后续走此线路）');
          activeLine = idx;
        }
        return data;
      } catch (e) {
        lastErr = e;
        if (e.kind === 'fatal') throw e;
        const tag = e.kind === '429' ? '限流' : '连接失败';
        log('  [' + LINES[idx].name + '·' + (m === 'file' ? '文件模式' : '直出模式') + '] ' + tag + '，' + (m === modes[modes.length - 1] ? '换下一条线路' : '换另一种模式') + '...');
      }
    }
  }
  throw lastErr || new Error('所有线路/模式均不可用');
}

// ---------- 自定义接口去水印（免密钥：只填地址，不含任何鉴权字段）----------
// cfg 字段：url, method, bodyType(multipart/base64/binary), fileField, extraBody,
//          respType(binary/json-url/json-base64), urlPath, b64Path
async function customRemove(filePath, cfg) {
  if (!cfg.url) throw new Error('自定义接口地址未填写');
  const buf = fs.readFileSync(filePath);
  const fileName = path.basename(filePath);
  const headers = {};
  const method = cfg.method || 'POST';
  const bodyType = cfg.bodyType || 'multipart';
  let reqOpts = { method, headers, timeout: cfg.timeout || 180000, rejectUnauthorized: true };

  if (bodyType === 'multipart') {
    let extra = {};
    if (cfg.extraBody) {
      try { extra = JSON.parse(cfg.extraBody); } catch (e) { throw new Error('附加参数不是合法 JSON：' + e.message); }
    }
    const mp = buildMultipart(extra, cfg.fileField || 'image', fileName, buf);
    reqOpts.body = mp.body;
    reqOpts.headers['Content-Type'] = mp.contentType;
  } else if (bodyType === 'json') {
    let payload = {};
    if (cfg.extraBody) {
      try { payload = JSON.parse(cfg.extraBody); } catch (e) { throw new Error('附加参数不是合法 JSON：' + e.message); }
    }
    if (!headers['Content-Type']) headers['Content-Type'] = 'application/json';
    reqOpts.body = JSON.stringify(payload);
  } else if (bodyType === 'base64') {
    let payload = {};
    if (cfg.extraBody) {
      try { payload = JSON.parse(cfg.extraBody); } catch (e) { throw new Error('附加参数不是合法 JSON：' + e.message); }
    }
    payload[cfg.fileField || 'image'] = buf.toString('base64');
    if (!headers['Content-Type']) headers['Content-Type'] = 'application/json';
    reqOpts.body = JSON.stringify(payload);
  } else if (bodyType === 'binary') {
    reqOpts.body = buf;
    if (!headers['Content-Type']) headers['Content-Type'] = 'application/octet-stream';
  }

  const r = await requestUrl(cfg.url, reqOpts);
  if (r.status === 429) throw new Error('429 限流');
  if (r.status < 200 || r.status >= 300) throw new Error('接口返回 HTTP ' + r.status + '：' + r.body.toString('utf8').slice(0, 120));

  const respType = cfg.respType || 'binary';
  if (respType === 'binary') {
    if (!sniffExt(r.body)) throw new Error('接口返回的不是图片：' + r.body.toString('utf8').slice(0, 120));
    return r.body;
  }
  // JSON 响应
  let j;
  try { j = JSON.parse(r.body.toString('utf8')); } catch (e) { throw new Error('接口返回的不是合法 JSON'); }
  if (respType === 'json-url') {
    const url = getByPath(j, cfg.urlPath || 'data.image_url');
    if (!url) throw new Error('JSON 中找不到图片地址（路径 ' + (cfg.urlPath || 'data.image_url') + '）');
    const img = await requestUrl(String(url), { method: 'GET', timeout: 120000 });
    if (img.status !== 200 || !sniffExt(img.body)) throw new Error('下载结果图片失败：HTTP ' + img.status);
    return img.body;
  }
  if (respType === 'json-base64') {
    const b64 = getByPath(j, cfg.b64Path || 'data.image');
    if (!b64) throw new Error('JSON 中找不到 base64 图片（路径 ' + (cfg.b64Path || 'data.image') + '）');
    const out = Buffer.from(String(b64).replace(/^data:image\/\w+;base64,/, ''), 'base64');
    if (!sniffExt(out)) throw new Error('base64 解码后不是图片');
    return out;
  }
  throw new Error('未知的响应格式');
}

// ---------- 预置平台（全部免费免key，参数已写死，用户只需下拉切换，无需填任何地址）----------
// verify: 该平台是否会改变像素。会改变像素的才做"原样返回"校验；只清元数据(像素不变)的不能校验，否则误报。
const PRESETS = {
  camscanner: {
    label: '扫描全能王·直出',
    verify: true,
    run: (filePath) => fetchWithFailover(filePath, 'raw')
  },
  camscanner_file: {
    label: '扫描全能王·文件模式',
    verify: true,
    run: (filePath) => fetchWithFailover(filePath, 'file')
  }
};

// 按平台获取去水印结果：全部预置，无需用户填写地址
async function fetchResult(filePath, s) {
  const p = PRESETS[s.platform] ? s.platform : 'camscanner';
  return await PRESETS[p].run(filePath);
}

// 用 Electron 内置 nativeImage 比较像素，判断云端是否原样返回
function looksUnchanged(origPath, outBuf) {
  try {
    const origBuf = fs.readFileSync(origPath);
    if (crypto.createHash('md5').update(origBuf).digest('hex') === crypto.createHash('md5').update(outBuf).digest('hex')) return true;
    if (!nativeImage) return false;
    const a = nativeImage.createFromBuffer(origBuf).toBitmap();
    const b = nativeImage.createFromBuffer(outBuf).toBitmap();
    if (!a.bitmap || !b.bitmap || a.width !== b.width || a.height !== b.height) return false;
    let sum = 0, count = 0;
    const len = Math.min(a.bitmap.length, b.bitmap.length);
    const step = Math.max(4, Math.floor(len / 4 / 20000) * 4); // 采样约 2 万像素
    for (let i = 0; i < len; i += step) {
      sum += Math.abs(a.bitmap[i] - b.bitmap[i]) + Math.abs(a.bitmap[i + 1] - b.bitmap[i + 1]) + Math.abs(a.bitmap[i + 2] - b.bitmap[i + 2]);
      count += 3;
    }
    const mean = count ? sum / count : 999;
    return mean < 0.5;
  } catch (e) {
    return false;
  }
}

function collectFiles(dir, recursive) {
  const out = [];
  function walk(d) {
    for (const name of fs.readdirSync(d)) {
      const p = path.join(d, name);
      let st;
      try { st = fs.statSync(p); } catch (e) { continue; }
      if (st.isDirectory()) { if (recursive) walk(p); }
      else if (IMAGE_EXTS.has(path.extname(name).toLowerCase())) out.push(p);
    }
  }
  if (!fs.existsSync(dir)) return out;
  walk(dir);
  return out.sort();
}

async function processOne(filePath, outPath, s) {
  const maxRetry = s.retries;
  let last = '';
  for (let attempt = 0; attempt <= maxRetry; attempt++) {
    if (stopFlag) return { status: 'fail', msg: '已停止' };
    try {
      if (attempt > 0) log('    自动重试 ' + attempt + '/' + maxRetry + ' ...');
      const data = await fetchResult(filePath, s);
      const preset = PRESETS[s.platform] || PRESETS.camscanner;
      // 只清元数据的平台不改像素，套"原样返回"校验会误报，故跳过
      if (s.verify && preset.verify && looksUnchanged(filePath, data)) {
        last = '云端返回原图（未去除）';
        if (attempt < maxRetry) { await sleep(2000 + attempt * 2000); continue; }
        return { status: 'nochange', msg: last };
      }
      let realExt = sniffExt(data) || path.extname(filePath);
      let final = outPath;
      if (path.extname(final).toLowerCase() !== realExt) final = path.basename(final, path.extname(final)) + realExt;
      fs.writeFileSync(final, data);
      return { status: 'ok', msg: path.basename(final) + ' (' + Math.round(data.length / 1024) + ' KB)' };
    } catch (e) {
      last = e.message || String(e);
      const wait = last.includes('429') ? 8000 + attempt * 4000 : 2000 + attempt * 2000;
      if (last.includes('429')) log('    触发限流，等待 ' + Math.round(wait / 1000) + 's 后重试...');
      if (attempt < maxRetry) await sleep(wait);
      else return { status: 'fail', msg: last };
    }
  }
  return { status: 'fail', msg: last };
}

// 自检：扫描全能王逐条测三线路；其它平台用第一张图跑一次该平台
async function checkLines(s) {
  if (running) return;
  running = true; stopFlag = false;
  uiEnabled(false); progress(0);
  try {
    const files = collectFiles(s.inputDir, s.recursive);
    if (!files.length) { log('[错误] 输入文件夹里没有找到图片，无法检测。'); return; }
    const p = PRESETS[s.platform] ? s.platform : 'camscanner';
    const mode = p === 'camscanner_file' ? 'file' : 'raw';
    log('=== 自检（' + PRESETS[p].label + '：' + LINES.length + ' 个 IP 入口）===');
    log('说明：这 3 个入口是同一个官方服务；自检会逐条验证，并校验是否真的去掉了水印。');
    let good = 0;
    for (let i = 0; i < LINES.length; i++) {
      if (stopFlag) break;
      const t0 = Date.now();
      try {
        const data = await runViaLine(files[0], i, mode);
        // 关键：不能只看"有没有返回图片"，必须校验水印是否真被去掉。
        // 服务端限流/降级时会返回原图或被重新编码但画面未变的图，旧版误判为"正常"。
        const unchanged = looksUnchanged(files[0], data);
        if (unchanged) {
          log('  ' + LINES[i].name + ' → 返回原图（未去水印，等同于不可用）：' + ((Date.now() - t0) / 1000).toFixed(1) + 's');
        } else {
          good++;
          log('  ' + LINES[i].name + ' → 正常，水印已去除（' + ((Date.now() - t0) / 1000).toFixed(1) + 's，' + Math.round(data.length / 1024) + ' KB）');
        }
      } catch (e) {
        log('  ' + LINES[i].name + ' → 不可用：' + (e.message || String(e)));
      }
    }
    if (good === 0) {
      log('自检结论：3 个入口都没能去掉水印。可试另一模式（直出/文件模式），或等几分钟避开官方限流。');
    } else {
      log('自检完成：' + good + '/' + LINES.length + ' 个入口可用；当前使用：' + LINES[activeLine].name);
    }
  } catch (e) {
    log('[异常] ' + (e && e.stack ? e.stack : String(e)));
  } finally {
    running = false; stopFlag = false;
    uiEnabled(true); status('就绪'); progress(100);
  }
}

async function runTest(s) {
  const files = collectFiles(s.inputDir, s.recursive);
  if (!files.length) { log('[错误] 输入文件夹里没有找到图片。'); return; }
  fs.mkdirSync(s.outputDir, { recursive: true });
  const first = files[0];
  const ext = path.extname(first).toLowerCase();
  const preview = path.join(s.outputDir, '_测试预览_' + ext);
  log('[测试] ' + path.basename(first));
  const r = await processOne(first, preview, s);
  if (r.status === 'ok') log('[测试完成] 已保存：' + preview);
  else log('[测试' + (r.status === 'nochange' ? '未去除' : '失败') + '] ' + r.msg);
}

async function runBatch(s) {
  const files = collectFiles(s.inputDir, s.recursive);
  if (!files.length) { log('[错误] 输入文件夹里没有找到图片。'); return; }
  fs.mkdirSync(s.outputDir, { recursive: true });
  const total = files.length;
  let done = 0, ok = 0, nochange = 0, failed = 0, skipped = 0;
  log('共发现 ' + total + ' 张图片，开始批量处理（' + s.paceLabel + '）...');
  for (const p of files) {
    if (stopFlag) break;
    const name = path.basename(p);
    const target = path.join(s.outputDir, name);
    if (fs.existsSync(target) && !s.overwrite) {
      log(name + ' → 已存在，跳过');
      skipped++; done++;
      progress(Math.round(done * 100 / total));
      continue;
    }
    log(name + ' → 处理中...');
    const r = await processOne(p, target, s);
    if (r.status === 'ok') { ok++; log(name + ' → 已去除 (' + r.msg.split(' (')[1]?.replace(')', '') + ' KB)'); }
    else if (r.status === 'nochange') { nochange++; log(name + ' → 未去除（云端识别）'); }
    else { failed++; log(name + ' → 失败：' + r.msg); }
    done++;
    progress(Math.round(done * 100 / total));
    status('处理中 ' + done + '/' + total + '（成功 ' + ok + '）');
    if (s.paceMs > 0 && done < total) await sleep(s.paceMs);
  }
  log('全部结束：已去除 ' + ok + '，未去除 ' + nochange + '（云端识别 ' + nochange + '），其他失败 ' + failed + '，跳过 ' + skipped + '。输出目录：' + s.outputDir);
  progress(100);
}

async function begin(task, s) {
  if (running) return;
  running = true; stopFlag = false; currentSettings = s;
  uiEnabled(false); progress(0);
  try {
    if (task === 'test') await runTest(s);
    else await runBatch(s);
  } catch (e) {
    log('[异常] ' + (e && e.stack ? e.stack : String(e)));
  } finally {
    running = false; stopFlag = false;
    uiEnabled(true); status('就绪');
  }
}

// ---------- IPC ----------
ipcMain.handle('get-defaults', () => {
  const desktop = app.getPath('desktop');
  return {
    inputDir: path.join(desktop, '水印图片'),
    outputDir: path.join(desktop, '水印图片_扫描全能王去水印')
  };
});
ipcMain.handle('choose-dir', async (e, current) => {
  const r = await dialog.showOpenDialog(win, { properties: ['openDirectory'], defaultPath: current || undefined });
  return r.canceled ? null : r.filePaths[0];
});
ipcMain.handle('open-dir', async (e, p) => {
  if (fs.existsSync(p)) await shell.openPath(p);
  else log('[提示] 输出文件夹还不存在。');
});
ipcMain.on('test-first', (e, s) => begin('test', s));
ipcMain.on('start-batch', (e, s) => begin('batch', s));
ipcMain.on('check-lines', (e, s) => checkLines(s));
ipcMain.on('stop-batch', () => { if (running) { stopFlag = true; log('已请求停止，当前图片处理完后退出...'); } });