'use strict';
const $ = (id) => document.getElementById(id);

function appendLog(msg) {
  const log = $('log');
  log.textContent += msg + '\n';
  log.scrollTop = log.scrollHeight;
}

const PLATFORM_NOTES = {
  camscanner: '免费免key，全自动。enhance 直接返回去水印后的图片，一步到位、速度快——日常首选。',
  camscanner_file: '免费免key，全自动。enhance 先生成结果文件、再单独下载图片，是官方同一引擎的另一条调用链路；直出链路临时异常时用它顶上。'
};

function savePlatformConfig() {
  try { localStorage.setItem('wmPlatform', $('selPlatform').value); } catch (e) {}
}

function settings() {
  const opt = $('selPace').selectedOptions[0];
  return {
    inputDir: $('inputDir').value.trim(),
    outputDir: $('outputDir').value.trim(),
    recursive: $('optSub').checked,
    overwrite: $('optOver').checked,
    verify: $('optVerify').checked,
    paceMs: Number($('selPace').value),
    paceLabel: opt ? opt.getAttribute('data-label') : '',
    retries: Number($('selRetry').value),
    platform: $('selPlatform').value
  };
}

function applyPlatformUI() {
  $('platformNote').textContent = PLATFORM_NOTES[$('selPlatform').value] || '';
}

function setEnabled(on) {
  ['btnTest', 'btnStart', 'btnCheck', 'btnInput', 'btnOutput', 'optSub', 'optOver', 'optVerify', 'selPace', 'selRetry'].forEach(id => {
    $(id).disabled = !on;
  });
  $('btnStop').disabled = on;
}

window.bridge.onLog(appendLog);
window.bridge.onStatus(t => { $('status').textContent = t; });
window.bridge.onProgress(v => { $('bar').style.width = v + '%'; });
window.bridge.onUI(setEnabled);

$('btnInput').onclick = async () => {
  const d = await window.bridge.chooseDir($('inputDir').value);
  if (d) $('inputDir').value = d;
};
$('btnOutput').onclick = async () => {
  const d = await window.bridge.chooseDir($('outputDir').value);
  if (d) $('outputDir').value = d;
};
$('btnOpen').onclick = () => window.bridge.openDir($('outputDir').value.trim());
$('selPlatform').onchange = () => { applyPlatformUI(); savePlatformConfig(); };
$('btnTest').onclick = () => window.bridge.testFirst(settings());
$('btnCheck').onclick = () => window.bridge.checkLines(settings());
$('btnStart').onclick = () => window.bridge.startBatch(settings());
$('btnStop').onclick = () => window.bridge.stopBatch();

(async () => {
  const d = await window.bridge.getDefaults();
  $('inputDir').value = d.inputDir;
  $('outputDir').value = d.outputDir;
  try {
    const saved = localStorage.getItem('wmPlatform');
    if (saved && $('selPlatform').querySelector('option[value="' + saved + '"]')) $('selPlatform').value = saved;
  } catch (e) {}
  applyPlatformUI();
  appendLog('v2.7：下拉改为扫描全能王两条真能去水印的全自动链路（直出/文件模式），已移除无效的 remove.sh / claudewatermark；某链路异常时自动切另一条。');
  appendLog('仅处理自己有版权或已获授权的素材；结果仅在本地保存。');
})();