# Source release checklist · 发布清单

**v0.1.0-alpha.1** is a public developer preview of source, tests and documentation. See [project contributions and upstream credits](../THIRD_PARTY.md). The unchecked hardware and quality items below remain open for a usable HarmonyOS build.

## Built-in branch

- [x] Cross-link the 4.5.12 and 5.1.2 Cycles cores, compile Blender-facing objects and check internal symbols with a relocatable link. See [scope and dependencies](BUILTIN.md).
- [x] In two desktop versions, exercise explicit local selection and GPU Compute, save and reopen edited geometry, switch devices, compare linear RGB and refuse six invalid cases per version.
- [ ] Pass strict stock CPU comparison on all scenes. All ten desktop comparisons exceed the absolute channel tolerance of 0.00001.
- [ ] Produce a complete HarmonyOS Blender build using the target RNA, CPython, application shell and runtime dependencies. Verify loading the actual built-in module.
- [ ] In a separately authorized slot, render fresh scenes locally in the target app. Validate device identity, no fallback, failures, cancellation and strict image quality. External tablet jobs do not count.

## Source distribution and earlier workflows

- [x] Separate Git root with an explicit file list, no imported project history.
- [x] Original scene generator, reproducible shader compilation and independent portable installation.
- [x] Local Vulkan versus original Cycles CPU, negative cases and zero-bounce control.
- [x] ARM64 cross-build and dynamic dependency inspection.
- [x] Stage required headers directly from upstream source trees. Compare independent builds on the same machine.
- [ ] Run a fresh clone on a second machine with independently installed prerequisites.
- [x] Blender 5.1.2 local host build, Cycles preference selection, scheduler, Combined buffer, cancellation and offline failures.
- [x] Verify one Stage render with the signed application and basic ARM64 library. Check the package, shader, input, counters and film against both desktop references. Keep raw receipts private.
- [x] Build the separate unsigned application and verify its native payloads. Test failure delivery, duplicate rejection and desktop route rejection in the desktop workflow.
- [x] Verify local TLS transport, application event handling, fresh geometry edits, Combined EXR identity and rejection of desktop images.
- [x] Verify 25 lighting controls on the desktop CPU and Vulkan builds. Rebuild the earlier application kernel for comparison.
- [ ] Run the updated shadow kernel on the tablet and repeat the closed-light controls.
- [ ] Verify the signed standalone app on the target. Test pairing, idle expiry, application suspension, user cancellation and device unavailability on a trusted network. Keep private pairing files and configured installations out of source releases.
- [ ] Collect the actual status and matching film from the new application. Record any unsupported input, driver failure and CPU discrepancy. The earlier application omitted the numeric status and failed strict CPU comparison.
- [ ] Coordinate separate device slots for subsequent candidates and verify each build independently.
- [x] Verify the external application handoff on hardware with two different scenes, both Blender selection paths and independent EXR readback. Both strict CPU comparisons failed.
- [ ] Verify the standalone paired application with both scenes and a live geometry edit. Exercise hardware failure, cancellation and disconnects on device. Test the scheduled ARM build separately.
- [ ] Verify full upstream Session integration before making any claim of that scope.
- [ ] Before making a hardware claim, record driver compatibility, aggregate errors and timings, and distinguish shader counters from hardware profiling.
- [x] Confirm GPL-3.0-or-later for project contributions, upstream notices, repository owner, name, visibility and source-only scope.
- [x] Review the allowlist, staged blobs, commit metadata, refs, links and source archive. Repeat for each release. The automated scan alone cannot establish that all content is safe to publish.
- [x] Obtain approval for a public source preview. No binary release is prepared.

本次仅公开源码、测试与文档。厂商 SDK、编译产物、便携版 Blender、设备标识、私有场景、测试输出和日志均不提交。桌面 C++ Device 和调度已验证，严格画质对照未过。旧应用完成两次 Blender 往返，浮点回读一致，原始状态码未留。新版独立应用已完成无签名打包。内置设备完整宿主、平板实测、新版调度库、阴影修正、配对直连和原版 Session 接入仍需分别验收。
