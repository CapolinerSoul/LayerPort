# Editing layered artwork

LayerPort 0.2 includes the PSD exporter. The .layers.json index has node IDs, positions, group names, visibility and masks. It also lists warnings for empty layers. This information belongs with the private project.

## Command line

    LayerPort.exe "avatar.inx" "art.psd" --cubism --samples 2
    LayerPort.exe "avatar.inp" "small.psd" --scale 0.5
    LayerPort.exe "avatar.inx" "smile.psd" --config pose.json

Use --samples 2 or 3 for smoother contours on small parts. Very large parts automatically use one sample. Use --scale to reduce size or memory demand. Existing outputs are protected against accidental replacement.

## Recovering hidden parts

Start with a regular export. Read the .layers.json file for parameter names, ranges and numeric part IDs. Make a separate UTF-8 file called pose.json if you need to choose a different expression. Replace the example names and IDs with the ones in your rig.

    {
      "pose": {"Mouth": [0.75, 0.8], "Costume": 0},
      "alternates": [
        {"name": "Coat on", "pose": {"Costume": 1}, "parts": [101, 102]}
      ]
    }

The base pose controls what is visible. Each alternate sets the geometry of the listed hidden parts in a chosen pose. Only include hidden part IDs in alternates. A numeric value controls one axis and a pair controls two axes. The optional canvas setting takes a width and height in pixels centered on the rig origin. Omit it for automatic bounds. The optional names object maps string IDs to custom layer names.

The suffix in square brackets keeps layer names unique. Layer order follows accumulated draw order. Layers are flat so parts in different node groups can overlap correctly. Hidden parts stay available if their selected pose has content. If a mouth is closed, some teeth or a tongue can be invisible in the masked export. Change the pose or disable the mask in the master to retrieve the artwork. For moving parts, restore unclipped artwork from the master and recreate dynamic clipping in Cubism.


The applied-mask copy clips pixels permanently. Use the master with editable masks to recover parts behind a clip. The PSD settings file is separate from the runtime settings.
