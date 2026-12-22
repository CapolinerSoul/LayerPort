# Format references

LayerPort writes little-endian Cubism 4.0 runtime sections from generated geometry. It uses its own exporter. It does not redistribute a Live2D runtime, copy an existing MOC3 template or include a model from a reference repository.

- [AyagamiDev community MOC3 file format description](https://github.com/AyagamiDev/docs/blob/main/model/moc3_file_format.md) covers object types, parameter mappings and deformer behavior.
- [StretchyStudio format notes](https://github.com/MangoLion/stretchystudio/blob/master/docs/live2d-export/MOC3_FORMAT.md) describe the storage layout, alignment and count fields.
- [py-moc3](https://github.com/Ludentes/py-moc3) provides an independent reference for typed section order.
- [VTube Studio model loading](https://github.com/DenchiSoft/VTubeStudio/wiki/Loading-your-own-Models) describes installation and runtime assets.
- [VTube Studio API](https://github.com/DenchiSoft/VTubeStudio) documents tracking input names and expression actions.
- [Cubism parameter reference](https://docs.live2d.com/en/cubism-editor-manual/standard-parameter-list/) describes conventional parameter IDs and ranges.

The program runs offline. The referenced projects and their test models are not required for export. Runtime validation uses a locally installed Core only when the optional tests request it.
