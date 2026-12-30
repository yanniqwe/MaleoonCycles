// SPDX-License-Identifier: GPL-3.0-or-later
import { fileIo as fs, picker } from '@kit.CoreFileKit';
import { common } from '@kit.AbilityKit';
import renderer from 'libmc_app.so';
import { Direct } from './Direct';

@Entry
@Component
struct Index {
  @State busy: boolean = false;
  @State status: string = '选择配对文件 tablet.json 开启自动接收';
  @State details: string = '';
  @State ready: boolean = false;
  @State online: boolean = false;
  private direct?: Direct;
  private output?: ArrayBuffer;
  private filename: string = '';

  private picker(): picker.DocumentViewPicker {
    const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
    return new picker.DocumentViewPicker(ctx);
  }

  private async load(uri: string, pairing: boolean = false): Promise<ArrayBuffer> {
    let opened: fs.File | undefined = undefined;
    try {
      const f = await fs.open(uri, fs.OpenMode.READ_ONLY);
      opened = f;
      const size = (await fs.stat(f.fd)).size;
      if (pairing ? (size < 128 || size > 16384) : (size < 248 || size > 524408 || (size - 120) % 128 !== 0)) {
        throw new Error('输入大小超出限制');
      }
      const bytes = new ArrayBuffer(size);
      if (await fs.read(f.fd, bytes) !== size) {
        throw new Error('读取不完整');
      }
      return bytes;
    } catch (e) {
      throw new Error((e as Error).message);
    } finally {
      if (opened) {
        try {
          await fs.close(opened);
        } catch (e) {
          throw new Error('无法关闭请求文件');
        }
      }
    }
  }

  aboutToDisappear(): void {
    if (this.direct) { this.direct.stop(); }
  }

  private async connect(): Promise<void> {
    if (this.busy || this.ready) { return; }
    if (this.direct) {
      this.direct.stop();
      return;
    }
    this.busy = true;
    try {
      const options = new picker.DocumentSelectOptions();
      options.maxSelectNumber = 1;
      const uris = await this.picker().select(options);
      if (uris.length !== 1) { return; }
      const data = await this.load(uris[0], true);
      const service = new Direct();
      this.direct = service;
      await service.start(data, (msg: string) => { this.status = msg; }, () => {
        this.online = false;
        this.direct = undefined;
        this.status = '自动接收已关闭';
        this.details = '';
      });
      this.online = true;
      this.details = '本次最多 30 分钟，系统挂起应用后可能中断';
    } catch (e) {
      if (this.direct) { this.direct.stop(); }
      this.status = '无法开启接收';
      this.details = '请核对配对文件、应用版本和本机网络地址。';
    } finally {
      this.busy = false;
    }
  }

  private async run(): Promise<void> {
    if (this.busy || this.ready) { return; }
    this.busy = true;
    this.details = '';
    try {
      const options = new picker.DocumentSelectOptions();
      options.maxSelectNumber = 1;
      const uris = await this.picker().select(options);
      if (uris.length !== 1) { return; }
      const packet = await this.load(uris[0]);
      const tag = new Uint8Array(packet, 8, 16);
      let name = '';
      for (let i = 0; i < tag.length; i++) {
        name += tag[i].toString(16).padStart(2, '0');
      }
      this.filename = name + '.mcf';
      this.status = '正在调用 Maleoon Vulkan';
      const response = await renderer.render(packet);
      const view = new DataView(response);
      const rc = view.getUint32(8, true);
      if (rc === 0) {
        if (view.getFloat32(132, true) !== 1) { throw new Error('设备路由不匹配'); }
        this.status = '渲染完成，请保存结果';
        this.details = view.getFloat32(136, true) + ' × ' + view.getFloat32(140, true) +
          '   ·   ' + view.getFloat32(144, true) + ' spp   ·   ' +
          (view.getFloat32(156, true) * 1000).toFixed(2) + ' ms';
      } else {
        this.status = '渲染失败，返回码 ' + rc;
        this.details = '可以保存失败回执。未生成图像。';
      }
      this.output = response;
      this.ready = true;
    } catch (e) {
      this.status = '无法渲染';
      this.details = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  private async save(): Promise<void> {
    if (this.busy || !this.output) { return; }
    this.busy = true;
    try {
      const options = new picker.DocumentSaveOptions();
      options.newFileNames = [this.filename];
      const uris = await this.picker().save(options);
      if (uris.length !== 1) { return; }
      const f = await fs.open(uris[0], fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC);
      try {
        if (await fs.write(f.fd, this.output) !== this.output.byteLength) {
          throw new Error('写入不完整');
        }
      } finally {
        await fs.close(f);
      }
      this.output = undefined;
      this.ready = false;
      this.status = '结果已保存';
      this.details = this.filename;
    } catch (e) {
      this.status = '保存失败，可重试';
      this.details = (e as Error).message;
    } finally {
      this.busy = false;
    }
  }

  build() {
    Column({ space: 18 }) {
      Text('MALEOON   /   VULKAN').fontSize(15).fontColor('#76DDD0').letterSpacing(2)
      Text('Cycles 渲染').fontSize(36).fontWeight(FontWeight.Bold).fontColor('#FFFFFF')
      Text('实验版   ·   单帧渲染   ·   仅使用平板 GPU').fontSize(15).fontColor('#BFCBDA')
      Divider().color('#334358')
      Text(this.status).fontSize(21).fontColor('#FFFFFF')
      Text(this.details).fontSize(15).fontColor('#BFCBDA')
      if (this.busy) { LoadingProgress().color('#76DDD0').width(32).height(32) }
      if (!this.ready) {
        Button(this.online ? '停止接收' : '连接 Blender')
          .backgroundColor('#76DDD0').fontColor('#10202E').enabled(!this.busy)
          .onClick(() => { this.connect(); })
      }
      if (!this.online) {
        Button(this.ready ? '保存回执和结果' : '手动选择场景文件')
          .backgroundColor('#334358').enabled(!this.busy)
          .onClick(() => { if (this.ready) { this.save(); } else { this.run(); } })
      }
      if (this.ready) {
        Button('丢弃本次结果').enabled(!this.busy).backgroundColor('#334358')
          .onClick(() => { this.output = undefined; this.ready = false; this.details = ''; this.status = '等待新请求'; })
      }
    }.padding(40).width('100%').height('100%').justifyContent(FlexAlign.Center)
      .backgroundColor('#101F31')
  }
}
