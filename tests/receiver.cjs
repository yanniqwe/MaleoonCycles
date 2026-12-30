// SPDX-License-Identifier: GPL-3.0-or-later
// Offline state-machine tests. Simulate socket events and errors, never a successful GPU film.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const ts = require(path.resolve(process.argv[2], 'sdk/default/openharmony/ets/build-tools/ets-loader/node_modules/typescript'));
const source = fs.readFileSync(path.resolve(__dirname, '../harmony/Direct.ets'), 'utf8');
const script = ts.transpileModule(source, { compilerOptions: {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2021
}}).outputText;
const random = () => crypto.randomBytes(32).toString('hex');
const pair = { version: 1, address: 'localhost', port: 48261, ca: 'test', cert: 'test',
  key: 'test', token: random(), library: random() };
pair.address = [127, 0, 0, 1].join('.');
const buf = b => Uint8Array.from(b).buffer;
const bytes = s => buf(Buffer.from(s));
const tick = () => new Promise(resolve => setImmediate(resolve));
class Events {
  constructor() { this.callbacks = {}; this.sent = []; this.closed = false; }
  on(type, cb) { this.callbacks[type] = cb; }
  async send(payload) { this.sent.push(Buffer.from(payload)); }
  async close() { this.closed = true; }
  async listen(opts) {
    assert.equal(opts.secureOptions.isBidirectionalAuthentication, true);
    assert.equal(opts.address.address, pair.address);
  }
  async fragments(data) {
    let n = 1;
    for (let i = 0; i < data.length;) {
      const view = data.subarray(i, i + n);
      this.callbacks.message({ message: buf(view) });
      i += view.length;
      n = Math.min(n * 2, 4096);
    }
    await tick();
  }
}
const listener = new Events();
const status = [];
let calls = 0;
let wrongDevice = false;
let expected;
const imports = {
  '@kit.NetworkKit': { socket: { Protocol: {}, constructTLSSocketServerInstance: () => listener } },
  '@kit.ArkTS': { util: { TextDecoder: { create: () => ({decodeToString: b => Buffer.from(b).toString()}) } } },
  './Build': { LIBRARY_ID: pair.library },
  'libmc_app.so': { default: { render: async raw => {
    calls++;
    assert.deepEqual(Buffer.from(raw), expected);
    const out = Buffer.alloc(wrongDevice ? 256 : 128);
    out.write('MCAPP001');
    out.writeUInt32LE(wrongDevice ? 0 : 8, 8);
    return buf(out);
  }}}
};
const mod = {};
vm.runInNewContext(script, { exports: mod, require: k => imports[k], setTimeout, clearTimeout });
const service = new mod.Direct();
function client() {
  const c = new Events();
  listener.callbacks.connect(c);
  return c;
}
function header(n) {
  const h = Buffer.alloc(76);
  h.write('MCLINK01');
  h.write(pair.token, 8, 'hex');
  h.write(pair.library, 40, 'hex');
  h.writeUInt32LE(n, 72);
  return h;
}
async function test() {
  await service.start(bytes(JSON.stringify(pair)), s => status.push(s), () => {});
  for (const index of [0, 8, 40]) {
    const c = client(), h = header(248);
    h[index] ^= 1;
    await c.fragments(h);
    assert.ok(c.closed && c.sent.length === 1);
  }
  for (const size of [0, 120, 249, 524536]) {
    const c = client();
    await c.fragments(header(size));
    assert.ok(c.closed && c.sent.length === 1);
  }
  assert.equal(calls, 0);
  for (const n of [248, 7800, 9336, 524408]) {
    const c = client();
    assert.equal(c.sent[0].toString(), 'MCOPEN01');
    assert.ok(client().closed);
    await c.fragments(header(n));
    assert.equal(c.sent[1].toString('ascii', 0, 8), 'MCREADY1');
    assert.equal(c.sent[1].subarray(8).toString('hex'), pair.library);
    expected = crypto.randomBytes(n);
    await c.fragments(expected);
    assert.equal(c.sent[2].readUInt32LE(8), 8);
    assert.ok(!c.closed);
    await c.fragments(Buffer.from('MCGOT001'));
    assert.ok(c.closed && status.at(-1).includes('8'));
  }
  wrongDevice = true;
  const c = client();
  await c.fragments(header(248));
  expected = Buffer.alloc(248);
  await c.fragments(expected);
  assert.ok(c.closed && c.sent.length === 2 && status.at(-1).includes('GPU'));
  assert.equal(calls, 5);
  service.stop();
  assert.ok(listener.closed && client().closed);
  console.log('PASS ArkTS event simulation, fragmented input, invalid peers, bounds, busy, GPU errors and wrong route');
}
test().catch(err => { console.error(err); process.exitCode = 1; }).finally(() => service.stop());
