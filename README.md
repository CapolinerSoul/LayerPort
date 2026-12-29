# LayerPort 0.4.1

This update reads nested control folders and recognizes extra head, gaze, mouth and blink labels. Joint keyforms sample interacting rotation, scale and deformation controls together within the mesh key budget. Parent warps and poses between keys remain approximations.

The bridge reads head rotation from VMC bone messages when the original Session binding uses the Head bone. If a tracker sends only blendshapes, use VTube Studio face tracking for those axes. On large profiles, equivalent signals can share one custom input while each Live2D output keeps its own smoothing. The export report lists customInputs and sharedOutputs. VTube Studio limits a plugin to 100 custom parameters across models. Native tracking inputs do not count. For profiles above the limit after sharing, reduce the number of distinct signals or export just the rig. See the [official API reference](https://github.com/DenchiSoft/VTubeStudio#creating-custom-parameters).

[Changelog](CHANGELOG.md)  ·  [Download for Windows x64](https://github.com/CapolinerSoul/LayerPort/releases/latest)  ·  [Setup guide](https://capolinersoul.github.io/LayerPort/)  ·  [Credits and dependencies](CREDITS.md)  ·  [GPL-3.0-only](LICENSE)

LayerPort converts classic Inochi2D Creator and Session files into a rigged VTube Studio model or an editable PSD. It runs locally. The rig exporter is experimental. Keep your original INX for editing.

## Choose a workflow

| Goal | Export option | What you need |
| --- | --- | --- |
| Track a model with VTube Studio alone | VTube Studio rig | A classic INX or INP |
| Keep Session controls, use MIDI or mix camera and voice | VTS rig + Session bindings | Embedded Session bindings and a running Puppetstring tracker |
| Edit a converted rig | Either VTS option with **Include editable Cubism project** | Cubism Editor for review and editing |
| Edit the artwork | Editable PSD | A classic INX or INP with embedded textures |

Upgrading from 0.3.x? Extract this release into a new folder. Existing bridge profiles can use voice mixing immediately. Export a new model folder for the lighting, movement and clipping changes. Keep your previous model until you have checked your mappings.

## One-click Windows launcher

1. Extract both executables and `_internal` into the same writable folder. Install Puppetstring and VTube Studio separately.
2. Choose **VTS rig + Session bindings** or use your previous bridge profile. Install the matching runtime in VTube Studio and select it once.
3. Open **Launcher settings** in LayerPort.exe. Choose Puppetstring.exe, VTube Studio.exe and LayerPort-bridge.json. Select microphone mixing if desired and save.
4. Disable **Open Session on startup** in Puppetstring. Close Inochi Session to free the tracking port. Enable **Start API** in VTube Studio and configure Advanced Lipsync for voice.
5. Open **LayerPort Launcher.exe**. It starts Puppetstring directly with `--tracking-only`. Approve the plugin on first use. Look for **Model connected** and **Puppetstring data received** in the log.

If paused, select the matching model. If Puppetstring was already running, switch to tracking-only mode manually. **Close session** requests a normal exit from apps the launcher started. Existing apps stay open. Check the system tray if an app remains running. Never share the local `.layerport-private` folder or bridge profile.

## Check the conversion

The rig exporter now groups composite members in local depth order. It translates simple ClipToLower stacks into masks, carries a composite blend onto normal children and recognizes single-axis eye movement from the bound translations. It also generates automatic breathing and body roll when the corresponding axes exist.

Open LayerPort-report.json and look for propertyTransfer. Each source parameter lists its properties, interpolation, generated axes, driver and notes. Manual means the output is present without an automatic input. Unbound means the source supplied no bindings. The report also lists the artist and license fields supplied by the input model. Preserve attribution and follow the creator's terms when sharing an export.

Composite effects, cubic transitions between keys, simultaneous controls and physics remain approximations. A successful load alone cannot verify the appearance of all poses.

## First export

1. Extract the whole archive. Keep the _internal folder next to LayerPort.exe. This build is unsigned. Use only trusted models that you have permission to convert.
2. Open LayerPort.exe or drop an INX or INP on it. Save your work in Creator first. Leave the source file unchanged until the export finishes.
3. Choose a destination on a drive with free space. Leave the optional settings empty for the first run. Select **VTube Studio rig**, then **Export**.
4. Open the new folder and check LayerPort-report.json. The report lists the inferred parameter IDs, tracking inputs, expressions, fitted deformations and limitations.
5. Place the complete model folder inside the Live2DModels directory opened from VTube Studio. Keep the textures and expressions inside the model folder. Select the new model in VTube Studio.
6. Calibrate tracking. First check neutral, blink and gaze. Next test mouth, turns and roll together. Inspect hand contacts and overlapping garments before streaming. Assign hotkeys for the generated expressions in VTube Studio. Each user chooses their own keys.

For editable artwork, choose **Editable PSD**. The second PSD option also creates a copy with applied masks for import into Cubism Editor. See PSD.md for the artwork workflow.

## Bring your Session controls

1. In Inochi Session, save a **classic INP with your bindings embedded**. An INX that already contains Session bindings also works. Check the tracker channel names in your existing Session setup.
2. Choose **VTS rig + Session bindings** in LayerPort. When prompted, pick Puppetstring’s `user-preferences.json` to include its active MIDI profile, or decline to use just the Session controls. A common location on Windows is `%APPDATA%\Puppetstring`.
3. Review `LayerPort-report.json` for linked axes, notes, unlinked channels and skipped formulas. Install the exported folder. Treat the export as private. The bridge profile includes the mapped signal names, supported expressions and notes. It does not include the full preferences file.
4. Start Puppetstring with the same profile. Direct its VMC output to the local machine, normally `127.0.0.1:39540`. Close Session if it uses the same port. Give Puppetstring access to the webcam. If another app holds the camera, stop that app’s camera tracking.
5. Load your model in VTube Studio, enable **Start API** and leave its default port at 8001. Click **Connect Puppetstring to VTube Studio** in LayerPort, then select the exported `LayerPort-bridge.json`. Authorize **LayerPort Bridge** in VTube Studio and keep the bridge window open. Reload the model once if its new custom inputs still appear in red.
6. Test neutral, blinking, toggles and release states. Click **Stop bridge** when finished. Keep the private plugin consent file in `.layerport-private` on your computer. Revoke plugin access in VTube Studio if you no longer use the bridge.

Puppetstring handles the pad device, toggle state, velocity and hold behavior. The bridge listens to the resulting local VMC blendshapes. It does not take exclusive control of your MIDI device, install a MIDI driver, or send keyboard shortcuts. Changing a pad in Puppetstring changes the outgoing signal. Re-export to update the note list and port. VTube Studio still requires a one-time approval for plugin access.

The importer reads ratio bindings, handles axis conversion and evaluates a limited arithmetic subset of Session expressions. Supported operations include BLEND, time, local variables, conditionals, comparison, basic arithmetic, min, max, clamp and several trig functions. The bridge uses its own expression parser. It does not execute Lua or load arbitrary plugin scripts. Unsupported bindings are skipped. Linear, one-shot, tracking-triggered clips can drive mapped axes. Other animation modes, timing, smoothing and mixed inputs may differ.

For a standalone VTube Studio setup, select the regular **VTube Studio rig** export. A linked export also saves the initial native settings as `LayerPort-native.json`. Back up your current settings and close VTube Studio before restoring those settings over the model’s `.vtube.json`. This restores the initial mappings and can reset later model adjustments.

### Mix microphone vowels with camera movement

1. Select your microphone and calibrate [Advanced Lipsync](https://github.com/DenchiSoft/VTubeStudio/wiki/Lipsync) in VTube Studio. Check that the vowel meters move when you speak.
2. In LayerPort, check **Mix VTube Studio microphone vowels and volume with camera tracking** before connecting the bridge. The status window shows when it receives lipsync input.
3. Try sustained A, I, U, E and O sounds, then smile silently. Silence preserves the camera pose. If the mouth stays still, check the bridge status and the linked mouth axes in the report. A model without linked mouth controls needs those controls mapped in Session first.

For a Windows shortcut, set the target to the full path of `LayerPort.exe` followed by `--connect "full path to the exported LayerPort-bridge.json" --voice`. Put quotation marks around paths with spaces. Keep shortcuts and bridge profiles private.

### Check a local API connection

If a different app owns `127.0.0.1:8001`, it may return HTTP 403 before VTube Studio can show the plugin dialog. LayerPort checks the VTube Studio API state before requesting authorization. In automatic mode it tries `127.0.0.1` and then `127.0.0.2` on the selected port. Both destinations are local. This does not change your VMC sender address.

The Windows release runs without a console. For diagnostic text, run this command from the included source folder with the Python dependencies installed. This check does not request plugin access or bind the VMC port.

    python app.py --bridge "Linked Avatar\LayerPort-bridge.json" --check-api

To select the second loopback address explicitly, use the following command.

    LayerPort.exe --connect "Linked Avatar\LayerPort-bridge.json" --api-host 127.0.0.2 --api-port 8001

If neither address works, check Start API and make sure the port matches VTube Studio. Authorize LayerPort in the app yourself.

## What transfers

The runtime includes indexed ArtMeshes, diffuse texture pages, normal and inverted clipping, parameter keyframes, mapped visibility and draw order. LayerPort separates the two axes of vector parameters. It samples controls with other source parameters at their defaults, builds joint keyform grids where practical, and fits warp grids for additional movements. Independent opacity controls use nested visibility deformers.

The main runtime files are .moc3, .model3.json, .cdi3.json and the texture pages. The .vtube.json file supplies suggested tracking links and hotkeys. Some rigs also get expression files, approximate pendulum settings and an idle motion for recognized flame controls. The MOC3 targets Cubism 4.0 runtime data.

### Editable Cubism project (experimental)

Select either rig workflow and check **Include editable Cubism project**. From the command line, add `--editable` to the rig command. It also works with `--session`.

Open `Editable/<name>.cmo3` in Cubism Editor and save a working copy. Keep that folder private when sharing a runtime. The project includes embedded artwork, editable meshes, clipping references, parameters, keyforms and fitted warp deformers. LayerPort writes the runtime independently. After editing, use Cubism Editor to export a new runtime into a separate folder.

Tested in Cubism Editor 5.3.05 with the SDK 5.0 target. Three test projects opened, saved and reopened. For a clean preview, toggle the green and pink deformer icons above the canvas to hide the gray guides. Inspect the default pose, masks, combined motion, draw order, blend modes and hidden layers before relying on it. Linear keys and warp grids approximate the original hierarchy. Supported pendulum groups are included in both the editable project and runtime. In Modeling → Physics Settings, rotate the head and watch the output parameters. The secondary axis uses a second pendulum angle to approximate vertical movement. Pitch contributes a small horizontal impulse. Check `skippedPhysics` for missing targets and duplicates. Tracking, MIDI and motion clips remain separate. Check `editable.omittedBindings` in LayerPort-report.json. Keep the INX and use the Cubism import PSD as a fallback.

## Known limits

- Classic TRNSRTS files with embedded PNG or TGA diffuse textures are supported. Other containers and compressed texture formats may fail. Portable builds require 64-bit Windows.
- Pose combinations, interpolation between keys, extreme rotation and overlapping limbs can differ from Inochi. The report's warpResiduals give individual fitting errors in source pixels before other movements are applied. They do not guarantee final rendered alignment.
- Hard light, emission, animated tints, stencil thresholds, out-of-plane rotation and advanced compositing are approximated or omitted. Static color tints are baked into texture pages. Mixed positive and inverted clipping on the same drawable stops the export.
- Physics and camera mappings are estimates. The optional bridge transfers supported control logic. The regular export uses native tracking suggestions. Test each toggle separately. Avoid activating several incompatible gestures at once.
- Large rigs can use several GB of memory. Keep the application running through texture packing and compilation. If export fails, read the error dialog and try a new output name. A folder ending in .in-progress may contain incomplete data.
- Share the release archive or a clean build. Keep personal data separate. Generated packages contain your artwork and pose data. The report and optional cache can reveal project information.

## Command line

    LayerPort.exe "avatar.inx" "Avatar VTS"
    LayerPort.exe "avatar.inp" "Avatar Test" --config "rig-settings.json"
    LayerPort.exe "avatar.inx" "Avatar PSD.psd" --cubism --samples 2
    LayerPort.exe "avatar.inp" "Linked Avatar" --session
    LayerPort.exe "avatar.inp" "With Pads" --puppetstring "user-preferences.json"
    LayerPort.exe --connect "With Pads\LayerPort-bridge.json" --api-port 8001

The second argument for rig export is a new directory. For repeated tests of the same input, add --cache poses.npz to save the sampled mesh data locally. Use a fresh cache if the input changes. Existing destinations are protected.

## Rig settings for custom models

The file example.settings.json illustrates the format. Use the exact source labels found under axes in your first LayerPort-report.json. A two-axis source has an X label and a Y label. Recognized IDs get automatic VTube Studio inputs. Adjust input sensitivity in the model settings inside VTube Studio.

- **axes** maps a source label to an optional id, reverse flag or two-number target range. The export needs distinct ASCII IDs starting with a letter.
- **expressions** maps source labels to values. A number creates an overwrite expression at that value. A false entry suppresses an automatic toggle.
- **straightAlpha** defaults to false for premultiplied textures. Set true when you know the source contains straight-alpha colors.
- **canvas** optionally sets a two-number pixel size centered on the model origin. By default the neutral vertex bounds determine the size.

For Session transfers, a `session` settings object accepts exported parameter IDs with optional `invertSignal` for ratio bindings, `outRange` in source units, or `smoothing`. Use `exclusiveGroups` to suppress the other members of a group when the first control is active. An example follows.

```json
{
  "session": {
    "ParamOutfit": {"invertSignal": true},
    "ParamSmile": {"smoothing": 5},
    "exclusiveGroups": [["ParamWave", "ParamRest", "ParamPoint"]]
  }
}
```

## Version checks

Use the [release policy](CHANGELOG.md#release-policy) when preparing a build. Set `VERSION` in `version.py`, add the new changelog entry below Unreleased and update the README heading, website badge and website changes section. The application and Windows build use that same constant.

Run `python version.py` before building. For a release, check its planned tag, title and preview status locally. Replace the example values with the version being built.

    python version.py --tag v0.4.0-beta.1 --title "LayerPort 0.4.0-beta.1 - Preview" --prerelease true

Use `--prerelease false` for a stable release. The Windows build stops on mismatched documents. GitHub Actions runs on pushes and pull requests, validates version tags, and audits release titles and prerelease status on publication or edits. These checks report errors without creating or changing releases.

## Source and tests

Use 64-bit Python 3.11 in a new virtual environment on Windows. From the source directory, install the pinned dependencies and run the following commands.

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -p "test_version.py"
    python build_windows.py
    python tests/transfer_test.py
    python tests/session_test.py dist/LayerPort/LayerPort.exe
    python tests/generic.py dist/LayerPort/LayerPort.exe new-test-folder
    python smoke_test.py dist/LayerPort/LayerPort.exe

The generic test constructs its own two-layer rig with a parent cage, custom XY motion, textures, a mask and opacity. Set VTSROOT to a separately installed VTube Studio directory to enable optional local numerical checks on Windows. No VTube Studio executable, Live2D SDK or character artwork is included.

See [CREDITS.md](CREDITS.md), [REFERENCES.md](REFERENCES.md) and the licenses folder for format references and third-party notices. This independent prototype is unaffiliated with Inochi2D, Live2D or VTube Studio.

## Lighting and animated reveals

Hard Light is approximated with additive blending. LayerPort limits unmasked opacity to 0.18 and masked opacity to 0.64. Set `hardLightLimit` and `maskedHardLightLimit` in the optional settings JSON to tune these limits. A value of 1 restores the old behavior.

For moving parts hidden until their final key with an earlier screen tint or emission pulse, LayerPort can fade the part into view with a short additive highlight. This approximation covers one-axis nearest switches with at least five keys. It leaves ordinary costume toggles alone. Use `"animatedReveals": false` to keep the exact switch timing. Check the approximations in LayerPort-report.json. Start with a fresh pose cache if these options change.

The bridge uses numeric lipsync values supplied locally by VTube Studio. LayerPort does not record audio. The voice mix can drive linked `ParamMouthOpenY`, `ParamMouthForm` and `ParamMouthWidth` channels. It defers to an active `ParamCheekPuff`. This approximates vowel shapes using the controls available on the model.