'use strict';
const $ = (id) => document.getElementById(id);

function appendLog(msg) {
  const log = $('log');
  log.textContent += msg + '\n';
  log.scrollTop = log.scrollHeight;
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
    retries: Number($('selRetry').value)
  };
}

function setEnabled(on) {
  ['btnTest', 'btnStart', 'btnInput', 'btnOutput', 'optSub', 'optOver', 'optVerify', 'selPace', 'selRetry'].forEach(id => {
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
$('btnTest').onclick = () => window.bridge.testFirst(settings());
$('btnStart').onclick = () => window.bridge.startBatch(settings());
$('btnStop').onclick = () => window.bridge.stopBatch();

(async () => {
  const d = await window.bridge.getDefaults();
  $('inputDir').value = d.inputDir;
  $('outputDir').value = d.outputDir;
  appendLog('v2.2：调用链 upload_file → enhance_image(mode=10) → 下载；无需 key、无需登录。');
  appendLog('仅处理自己有版权或已获授权的素材；结果仅在本地保存。');
})();
