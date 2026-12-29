# LayerPort changelog

## [Unreleased]

## [0.4.1] - 2026-12-29

- Read nested parameter folders and recognize additional head, eye and mouth controls.
- Sample combined mesh transforms for runtime and editable projects and refine rotation arcs.
- Import VMC head rotation bindings and share equivalent bridge inputs on large rigs while preserving per-output smoothing.

## [0.4.0] - 2026-12-28

- Added LayerPort Launcher.exe with local app and bridge settings, direct Puppetstring tracking-only startup, integrated logs, optional voice mixing and one-click shutdown. Existing apps stay open.
- Added optional experimental Cubism projects with embedded artwork, meshes, warp deformers, keyforms and editable pendulums. Reports list skipped physics and omitted bindings.
- Improved draw order, rotation sampling and combined arm and accessory poses.
- Added version checks for the app, Windows metadata, documentation and GitHub releases.

## [0.3.3] - 2026-12-27

- Added a bridge window and optional microphone vowel and volume mixing with camera input.
- Improved masking, composite order, gaze, breathing, body roll and fine mesh deformation.
- Reduced excessive Hard Light brightness and added gradual visibility for supported animated reveals.
- Added a property transfer report for automatic, manual and unbound controls.

## [0.3.1] - 2026-12-22

- Fixed local port conflicts by verifying the VTube Studio API before authorization and trying a second loopback address.

## [0.3.0] - 2026-12-22

- First public release. Export classic Inochi2D files to a VTube Studio runtime model or layered PSD.
- Added Session binding transfer and a local Puppetstring bridge with MIDI profile support.

## Version history

The 0.1 and 0.2 prototypes were internal. The 0.3.2 build also stayed internal. Its tested changes shipped in 0.3.3. The three original public tags remain unchanged. Dates use UTC.

## Release policy

Follow [Semantic Versioning](https://semver.org/) with the following project conventions going forward.

- Increase the patch number for compatible fixes, for example 0.3.4.
- Increase the minor number for new features, for example 0.4.0. Reset the patch number to zero.
- Use 1.0.0 for the first stable public interface. After that, increase the major number for incompatible changes.
- Use optional numbered stages in order. For example, 0.4.0-alpha.1 is an internal preview, 0.4.0-beta.1 is for public testing and 0.4.0-rc.1 is a release candidate. Start each stage at 1 and increment by one. Mark any public preview as a GitHub prerelease.
- Keep work in Unreleased until preparing a version. Give each numbered build a bracketed heading here, newest first. Private previews need no public tag. Never reuse or move a published version.

[0.3.3]: https://github.com/CapolinerSoul/LayerPort/releases/tag/v0.3.3
[0.3.1]: https://github.com/CapolinerSoul/LayerPort/releases/tag/v0.3.1
[0.3.0]: https://github.com/CapolinerSoul/LayerPort/releases/tag/v0.3.0
