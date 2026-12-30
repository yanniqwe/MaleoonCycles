// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the unchanged ArkTS state machine. Only the local socket and N-API bindings are replaced.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const tls = require('node:tls');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const [sdk, python, root, lib] = process.argv.slice(2);
const ts = require(path.resolve(sdk, 'ets/build-tools/ets-loader/node_modules/typescript'));
const source = fs.readFileSync(path.resolve(__dirname, '../harmony/Direct.ets'), 'utf8');
const script = ts.transpileModule(source, { compilerOptions: {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2021
}}).outputText;
const file = path.join(root, 'pair/tablet.json');
const pair = JSON.parse(fs.readFileSync(file, 'utf8'));
assert.equal(pair.address, [127, 0, 0, 1].join('.'));
const bytes = b => Uint8Array.from(b).buffer;
const log = s => fs.appendFileSync(path.join(root, 'events.txt'), s + '\n');

class Peer {
  constructor(s) {
    this.conn = s;
    assert.ok(s.authorized);
    s.setNoDelay(true);
  }
  on(k, f) {
    if (k !== 'message') return this.conn.on(k, f);
    this.conn.on('data', chunk => {
      // Each TLS read starts with a one-byte fragment.
      for (let i = 0, n = 1; i < chunk.length; n = Math.min(2048, n * 3)) {
        const part = chunk.subarray(i, i + n);
        f({message: bytes(part)});
        i += part.length;
      }
    });
  }
  send(buf) {
    return new Promise((ok, err) => this.conn.write(Buffer.from(buf), e => e ? err(e) : ok()));
  }
  async close() { this.conn.end(); }
}

class Listener {
  events = {};
  on(k, f) { this.events[k] = f; }
  async listen(opts) {
    const a = opts.secureOptions;
    assert.equal(a.isBidirectionalAuthentication, true);
    assert.equal(opts.address.address, pair.address);
    this.server = tls.createServer({
      key: a.key, cert: a.cert, ca: a.ca, minVersion: 'TLSv1.2',
      requestCert: true, rejectUnauthorized: true
    }, s => this.events.connect(new Peer(s)));
    this.server.on('error', () => this.events.error());
    await new Promise((ok, err) => {
      this.server.once('error', err);
      this.server.listen(opts.address.port, opts.address.address, ok);
    });
  }
  async close() { if (this.server?.listening) this.server.close(); }
}

let calls = 0;
async function render(raw) {
  const data = Buffer.from(raw);
  const id = ++calls;
  fs.writeFileSync(path.join(root, id + '.mc'), data, {flag: 'wx'});
  const job = spawnSync(python, ['-B', path.join(__dirname, 'interop.py'), '--reply', lib],
    {input: data, timeout: 15000, windowsHide: true, maxBuffer: 1024 * 1024});
  assert.equal(job.status, 0);
  const response = job.stdout;
  assert.equal(response.toString('ascii', 0, 8), 'MCAPP001');
  const rc = response.readUInt32LE(8);
  if (rc === 0) assert.equal(response.readFloatLE(132), 0);
  log('native ' + id + ' ' + rc);
  return bytes(response);
}
const imports = {
  '@kit.NetworkKit': { socket: { Protocol: {}, constructTLSSocketServerInstance: () => new Listener() } },
  '@kit.ArkTS': { util: { TextDecoder: { create: () => ({decodeToString: b => Buffer.from(b).toString()}) } } },
  './Build': { LIBRARY_ID: pair.library },
  'libmc_app.so': { default: { render } }
};
const mod = {};
vm.runInNewContext(script, {exports: mod, require: k => imports[k], setTimeout, clearTimeout});
const service = new mod.Direct();
process.stdin.resume();
process.stdin.on('end', () => service.stop());
service.start(bytes(fs.readFileSync(file)), log, () => log('stopped'))
  .then(() => fs.writeFileSync(path.join(root, 'ready'), '1', {flag: 'wx'}))
  .catch(() => process.exit(3));
