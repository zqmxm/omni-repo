const { contextBridge, ipcRenderer } = require('electron');

function on(channel, cb) {
  ipcRenderer.on(channel, (e, ...args) => cb(...args));
}

contextBridge.exposeInMainWorld('bridge', {
  getDefaults: () => ipcRenderer.invoke('get-defaults'),
  chooseDir: (p) => ipcRenderer.invoke('choose-dir', p),
  openDir: (p) => ipcRenderer.invoke('open-dir', p),
  testFirst: (s) => ipcRenderer.send('test-first', s),
  startBatch: (s) => ipcRenderer.send('start-batch', s),
  checkLines: (s) => ipcRenderer.send('check-lines', s),
  stopBatch: () => ipcRenderer.send('stop-batch'),
  onLog: (cb) => on('engine-log', cb),
  onStatus: (cb) => on('engine-status', cb),
  onProgress: (cb) => on('engine-progress', cb),
  onUI: (cb) => on('engine-ui', cb)
});