// SPDX-License-Identifier: GPL-3.0-or-later
import { socket } from '@kit.NetworkKit';
import { util } from '@kit.ArkTS';
import renderer from 'libmc_app.so';
import { LIBRARY_ID } from './Build';

interface Pair {
  version: number;
  address: string;
  port: number;
  library: string;
  token: string;
  ca: string;
  cert: string;
  key: string;
}

function hex(text: string): Uint8Array {
  if (typeof text !== 'string' || !/^[a-f0-9]{64}$/.test(text)) {
    throw new Error('配对数据无效');
  }
  const out = new Uint8Array(32);
  for (let i = 0; i < 32; i++) {
    out[i] = Number.parseInt(text.substring(i * 2, i * 2 + 2), 16);
  }
  return out;
}

function marker(text: string): Uint8Array {
  const out = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) { out[i] = text.charCodeAt(i); }
  return out;
}

function matches(data: Uint8Array, prefix: Uint8Array): boolean {
  let mismatch: number = 0;
  for (let i = 0; i < prefix.length; i++) { mismatch |= data[i] ^ prefix[i]; }
  return mismatch === 0;
}

// Accumulate a fixed-size hello, then exactly one bounded MCINPUT1 frame.
class Session {
  private client: socket.TLSSocketConnection;
  private expected: Uint8Array;
  private bytes: Uint8Array = new Uint8Array(76);
  private offset: number = 0;
  private phase: number = 0;
  private timer: number = -1;
  private result: string = '';
  private report: (message: string) => void;
  private release: () => void;

  constructor(client: socket.TLSSocketConnection, token: Uint8Array,
    report: (message: string) => void, release: () => void) {
    this.client = client;
    this.expected = new Uint8Array(72);
    this.expected.set(marker('MCLINK01'));
    this.expected.set(token, 8);
    this.expected.set(hex(LIBRARY_ID), 40);
    this.report = report;
    this.release = release;
  }

  start(): void {
    this.timer = setTimeout(() => this.end('请求未完整到达'), 15000);
    this.client.on('error', () => this.end('连接中断'));
    this.client.on('close', () => this.end('连接已关闭'));
    this.client.on('message', (msg: socket.SocketMessageInfo) => {
      this.accept(msg.message).catch(() => this.end('请求无效或设备执行失败'));
    });
    this.client.send(marker('MCOPEN01').buffer).catch(() => this.end('握手失败'));
  }

  end(message: string): void {
    if (this.phase === 3) { return; }
    this.phase = 3;
    clearTimeout(this.timer);
    this.client.close().catch(() => {});
    this.release();
    this.report(message);
  }

  private async accept(part: ArrayBuffer): Promise<void> {
    if (this.phase === 3) { return; }
    if (this.phase === 2 || part.byteLength > this.bytes.length - this.offset) {
      this.end('请求长度错误');
      return;
    }
    this.bytes.set(new Uint8Array(part), this.offset);
    this.offset += part.byteLength;
    if (this.offset !== this.bytes.length) { return; }
    if (this.phase === 4) {
      this.end(matches(this.bytes, marker('MCGOT001')) ? this.result : '接收确认无效');
      return;
    }
    if (this.phase === 0) {
      const n = new DataView(this.bytes.buffer).getUint32(72, true);
      if (!matches(this.bytes, this.expected) || n < 248 || n > 524408 || (n - 120) % 128 !== 0) {
        this.end('配对或场景大小不匹配');
        return;
      }
      this.phase = 1;
      this.bytes = new Uint8Array(n);
      this.offset = 0;
      const reply = new Uint8Array(40);
      reply.set(marker('MCREADY1'));
      reply.set(hex(LIBRARY_ID), 8);
      try {
        await this.client.send(reply.buffer);
      } catch (e) { this.end('握手应答未送达'); }
      return;
    }
    this.phase = 2;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.end('渲染或回传超时'), 120000);
    this.report('正在用 Maleoon 渲染');
    const response = await renderer.render(this.bytes.buffer);
    if (!this.active()) { return; }
    const view = new DataView(response);
    const rc = view.getUint32(8, true);
    if (rc === 0 && view.getFloat32(132, true) !== 1) {
      this.end('已拒绝非平板 GPU 结果');
      return;
    }
    this.result = rc === 0 ? '电脑已接收 ' + view.getFloat32(136, true) + ' × ' +
      view.getFloat32(140, true) + '，等待下一帧' : '设备错误码 ' + rc + ' 已回传';
    for (let i = 0; i < response.byteLength; i += 16384) {
      if (!this.active()) { return; }
      if (i + 16384 >= response.byteLength) {
        this.phase = 4;
        this.offset = 0;
        this.bytes = new Uint8Array(8);
        clearTimeout(this.timer);
        this.timer = setTimeout(() => this.end('等待电脑确认超时'), 10000);
      }
      try {
        await this.client.send(response.slice(i, Math.min(i + 16384, response.byteLength)));
      } catch (e) {
        this.end('回传中断');
        return;
      }
    }

  }

  private active(): boolean { return this.phase === 2; }
}

export class Direct {
  private server: socket.TLSSocketServer = socket.constructTLSSocketServerInstance();
  private current?: Session;
  private enabled: boolean = false;
  private expiry: number = -1;
  private until: number = 0;
  private stopped: () => void = () => {};

  async start(raw: ArrayBuffer, report: (message: string) => void, stopped: () => void): Promise<void> {
    const text = util.TextDecoder.create('utf-8').decodeToString(new Uint8Array(raw));
    const pair = JSON.parse(text) as Pair;
    if (pair.version !== 1 || pair.library !== LIBRARY_ID || typeof pair.address !== 'string' ||
      !/^\d{1,3}(\.\d{1,3}){3}$/.test(pair.address) || pair.address.startsWith('0.') ||
      !Number.isInteger(pair.port) || pair.port < 1024 || pair.port > 65535 ||
      !pair.cert || !pair.ca || !pair.key) {
      throw new Error('配对资料与当前应用不匹配');
    }
    const token = hex(pair.token);
    const settings: socket.TLSConnectOptions = {
      address: { address: pair.address, port: pair.port, family: 1 },
      secureOptions: {
        ca: [pair.ca], cert: pair.cert, key: pair.key, isBidirectionalAuthentication: true,
        protocols: [socket.Protocol.TLSv12, socket.Protocol.TLSv13]
      }
    };
    this.stopped = stopped;
    this.server.on('connect', (client: socket.TLSSocketConnection) => {
      if (!this.enabled || this.current || Date.now() >= this.until) {
        client.close().catch(() => {});
        return;
      }
      this.current = new Session(client, token, report, () => { this.current = undefined; });
      this.current.start();
    });
    this.server.on('error', () => { this.stop(); });
    try {
      await this.server.listen(settings);
    } catch (e) {
      this.stop();
      throw new Error('无法在配对地址接收请求');
    }
    this.enabled = true;
    this.until = Date.now() + 1800000;
    this.expiry = setTimeout(() => { this.stop(); }, 1800000);
    report('已配对，等待 Blender 渲染请求');
  }

  stop(): void {
    clearTimeout(this.expiry);
    this.enabled = false;
    if (this.current) { this.current.end('已停止接收'); }
    this.server.close().catch(() => {});
    this.stopped();
  }
}
