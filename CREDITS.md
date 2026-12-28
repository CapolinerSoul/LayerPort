# LayerPort credits

LayerPort is an independent project by [CapolinerSoul](https://github.com/CapolinerSoul), developed with OpenAI Codex assistance. Original LayerPort code is published under [GPL-3.0-only](LICENSE). The included third-party licenses and notices apply to their respective components. The program was developed using format documentation, public implementation references and local compatibility tests. No external avatar database, training dataset, model collection or hosted conversion service is required or bundled.

## Software and formats

- [PSD2Live contributors](https://github.com/tsunehimatoi/psd2live) for the [Cubism SDK target version table](https://github.com/tsunehimatoi/psd2live/blob/master/targets/cubism/src/main/kotlin/io/github/psd2live/targets/cubism/cmo3/format/Cmo3TargetVersion.kt) used to verify project metadata and the [physics field definitions](https://github.com/tsunehimatoi/psd2live/blob/master/targets/cubism/src/main/kotlin/io/github/psd2live/targets/cubism/Cmo3Physics.kt) consulted for editable pendulums.

- [Stretchy Studio](https://github.com/MangoLion/stretchystudio) by Nguyen Phan, copyright 2026. [MIT license and notice](StretchyStudio-LICENSE.txt). LayerPort incorporates the [Python CAFF packer, constants and multi-mesh project example](https://github.com/MangoLion/stretchystudio/tree/master/docs/live2d-export/scripts) with adaptations for Inochi textures, parameters, meshes, masks and keyforms. The [JavaScript writer](https://github.com/MangoLion/stretchystudio/blob/master/src/io/live2d/cmo3writer.js) and [physics writer](https://github.com/MangoLion/stretchystudio/blob/master/src/io/live2d/cmo3/physics.js) also informed project metadata, warp serialization, coordinate handling and physics. [Live2D Cubism Web Framework](https://github.com/Live2D/CubismWebFramework/blob/develop/src/physics/cubismphysics.ts) was consulted for output scaling. Include the MIT notice with source and binaries.

| Source and contributors | Use in LayerPort |
| --- | --- |
| [Inochi2D Project](https://github.com/Inochi2D/inochi2d), [Inochi Creator](https://github.com/Inochi2D/inochi-creator), [Inochi Session](https://github.com/Inochi2D/inochi-session) and [documentation](https://docs.inochi2d.com/) | Classic puppet containers, parameter conventions, mesh behavior and Session extension compatibility |
| [AR14.works, Puppetstring VTuber Tracking](https://store.steampowered.com/app/3081040/Puppetstring_VTuber_Tracking/) | Profile and blendshape compatibility. The user runs their own tracker. |
| [Virtual Motion Capture Protocol contributors](https://protocol.vmc.info/english.html) and [Open Sound Control, CNMAT at UC Berkeley](https://opensoundcontrol.stanford.edu/spec-1_0.html) | VMC blendshape messages and OSC packets |
| [Live2D Inc., Cubism parameter reference](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/) | Parameter IDs, conventional ranges and runtime compatibility testing |
| [DenchiSoft, VTube Studio](https://github.com/DenchiSoft/VTubeStudio), [plugin API](https://github.com/DenchiSoft/VTubeStudio/wiki/Plugins) and [lipsync documentation](https://github.com/DenchiSoft/VTubeStudio/wiki/Lipsync) | Local WebSocket protocol, installation, tracking and expressions |
| [AyagamiDev and documentation contributors](https://github.com/AyagamiDev/docs/blob/main/model/moc3_file_format.md) | Community MOC3 format and deformer reference |
| [MangoLion and StretchyStudio contributors](https://github.com/MangoLion/stretchystudio/blob/master/docs/live2d-export/MOC3_FORMAT.md) | MOC3 storage layout, section alignment and counts |
| [Ludentes and py-moc3 contributors](https://github.com/Ludentes/py-moc3) | Independent reference for typed section order |
| [Adobe, Photoshop file format](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) | PSD file structure and layer masks |

The runtime writer is implemented in this repository. The above applications, SDKs, community projects and proprietary test files are not distributed in the download. See [the format notes](REFERENCES.md) for details. All public tests use generated geometry. A local installation of VTube Studio can optionally check the generated data with its own Cubism Core.

## Code, libraries and distribution

| Component | Authors and notices |
| --- | --- |
| [CPython](https://github.com/python/cpython) and standard library | Python Software Foundation, Guido van Rossum and contributors. [Python notices](licenses/Python.txt) include component notices for the accompanying runtime. |
| [Tcl and Tk](https://www.tcl.tk/) | Tcl Core Team, Regents of the University of California, Sun Microsystems, Scriptics, ActiveState, Apple and contributors. [License](licenses/Tk.txt) |
| [NumPy](https://github.com/numpy/numpy) | NumPy developers and contributors. [License and third-party notices](licenses/numpy.txt) include OpenBLAS, LAPACK and compiler runtime acknowledgments. |
| [Pillow](https://github.com/python-pillow/Pillow) and PIL | Jeffrey A. Clark, Fredrik Lundh, Secret Labs AB and contributors. [Pillow and codec licenses](licenses/pillow.txt) |
| [psd-tools](https://github.com/psd-tools/psd-tools) | Kota Yamaguchi and contributors. [License](licenses/psd-tools.txt) |
| [attrs](https://github.com/python-attrs/attrs) | Hynek Schlawack and contributors. [License](licenses/attrs.txt) |
| [websockets](https://github.com/python-websockets/websockets) | Aymeric Augustin and contributors. [License](licenses/websockets.txt) |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | PyInstaller Development Team, Giovanni Bajo and McMillan Enterprises. [License and bootloader exception](licenses/PyInstaller.txt) |
| [Microsoft Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) | Microsoft Corporation, runtime dependencies of the Windows build |
| [OpenSSL](https://www.openssl.org/) and [libffi](https://github.com/libffi/libffi) | OpenSSL Project, Eric Young, Tim Hudson, Anthony Green, Red Hat and contributors. [Notices](licenses/Python.txt) |

This product includes software developed by the OpenSSL Project for use in the OpenSSL Toolkit (http://www.openssl.org/). This product includes cryptographic software written by Eric Young (eay@cryptsoft.com). This product includes software written by Tim Hudson (tjh@cryptsoft.com).

Dependency versions are in [requirements.txt](requirements.txt). The GPL license text comes from the Free Software Foundation via [GitHub’s license API](https://api.github.com/licenses/gpl-3.0). Product names and trademarks belong to their respective owners. Inclusion here does not imply approval or sponsorship.