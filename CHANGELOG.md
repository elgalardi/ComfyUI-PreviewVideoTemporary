# Changelog

## 1.2.3 - 2026-08-06

- Removed the custom video sizing and minimum-height overrides so Preview Video
  now uses the same native preview layout, aspect-ratio handling, and resize
  behavior as ComfyUI's Save Video node.
- Retained temporary storage, workflow metadata, named downloads, and the media
  information footer.

## 1.2.2 - 2026-08-06

- Fixed the first generated video remaining collapsed until the node was
  manually resized. The preview now receives a one-time aspect-aware initial
  height after the browser loads its media dimensions.
- Preserved unrestricted manual resizing after the initial layout correction.

## 1.2.1 - 2026-08-05

- Renamed the GitHub repository to `ComfyUI-PreviewVideo` and updated all
  repository, documentation, issue tracker, icon, and installation links.

## 1.2.0 - 2026-08-05

- Added ComfyUI filename-template expansion, including date patterns such as
  `%date:yyyy-MM-dd%`.
- Fixed the first generated video appearing collapsed until the node was
  manually resized.
- Added a customizable preview filename that is also used as the suggested
  filename when saving the video from the preview menu.
- Added an explicit **Save video** node-menu action so browsers preserve the
  configured filename consistently, matching VHS behavior.
- The native player's three-dot **Download** action now receives the configured
  filename instead of naming every download `view`.
- Added a compact preview summary with resolution, frame count, frame rate, and
  duration.
- Reduced the native preview widget's minimum height for this node so it remains
  freely resizable after a video has loaded.
- Updated preview detection for current ComfyUI frontend widgets instead of
  depending on a single hard-coded native minimum height.

## 1.1.0 - 2026-08-03

- Renamed the visible preview node to `Preview Video` while preserving its node ID.
- Added optional VHS-compatible workflow metadata directly to `Preview Video`,
  so videos downloaded from the preview retain their workflow.

## 1.0.0 - 2026-08-03

- Initial release.
- Added temporary playable previews for native ComfyUI `VIDEO` values.
- Added automatic container/codec selection and optional H.264 CRF control.
- Added `VIDEO` passthrough output.
