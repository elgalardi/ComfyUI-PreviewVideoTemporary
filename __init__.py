import json
import mimetypes
import os
import re
import uuid
from urllib.parse import quote

import av
import folder_paths
from aiohttp import web
from comfy_api.latest import ComfyExtension, Input, Types, io, ui
from comfy.cli_args import args
from server import PromptServer
from typing_extensions import override


def _sanitize_filename(value: str) -> str:
    """Return a safe filename stem while preserving readable Unicode text."""
    value = os.path.basename((value or "").strip())
    value = os.path.splitext(value)[0]
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).rstrip(" .")
    return value[:120] or "ComfyUI_preview"


@PromptServer.instance.routes.get("/preview-video/view")
async def view_preview_video(request):
    """Serve this node's temporary videos with a browser-friendly filename."""
    filename = os.path.basename(request.rel_url.query.get("filename", ""))
    subfolder = request.rel_url.query.get("subfolder", "")
    if not filename or ".." in subfolder or os.path.isabs(subfolder):
        return web.Response(status=400)

    temp_dir = os.path.abspath(folder_paths.get_temp_directory())
    target_dir = os.path.abspath(os.path.join(temp_dir, subfolder))
    if os.path.commonpath((target_dir, temp_dir)) != temp_dir:
        return web.Response(status=403)

    file_path = os.path.join(target_dir, filename)
    if not os.path.isfile(file_path):
        return web.Response(status=404)

    ascii_name = filename.encode("ascii", "ignore").decode("ascii") or "video"
    ascii_name = ascii_name.replace("\\", "_").replace('"', "_")
    disposition = (
        f'inline; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )
    return web.FileResponse(
        file_path,
        headers={
            "Content-Disposition": disposition,
            "Content-Type": mimetypes.guess_type(filename)[0] or "video/mp4",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _format_video_info(video: Input.Video, width: int, height: int) -> str:
    """Build the compact media summary displayed below the preview."""
    frame_count = video.get_frame_count()
    frame_rate = float(video.get_frame_rate())
    duration = frame_count / frame_rate if frame_rate > 0 else 0.0
    fps = f"{frame_rate:.3f}".rstrip("0").rstrip(".")
    return f"{width} × {height} · {frame_count} frames · {fps} fps · {duration:.2f} s"


class _PreviewVideoWithInfo(ui.PreviewVideo):
    def __init__(
        self,
        values: list[ui.SavedResult],
        video_info: str,
        download_name: str,
    ):
        super().__init__(values)
        self.video_info = video_info
        self.download_name = download_name

    def as_dict(self):
        result = super().as_dict()
        result["video_info"] = (self.video_info,)
        result["preview_video_download_name"] = (self.download_name,)
        return result


def _remux_with_vhs_comment(source_path: str, output_path: str, metadata: dict) -> None:
    """Stream-copy an MP4 while writing the classic comment atom VHS reads."""
    with av.open(source_path, mode="r") as source:
        with av.open(
            output_path,
            mode="w",
            format="mp4",
            options={"movflags": "faststart"},
        ) as output:
            output.metadata["comment"] = json.dumps(metadata)
            stream_map = {}
            for stream in source.streams:
                if stream.codec_context is None:
                    continue
                stream_map[stream] = output.add_stream_from_template(
                    stream,
                    opaque=True,
                )

            for packet in source.demux():
                if packet.stream in stream_map and packet.dts is not None:
                    packet.stream = stream_map[packet.stream]
                    output.mux(packet)


class PreviewVideoTemporary(io.ComfyNode):
    """Encode a VIDEO for the UI without placing it in the output folder."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PreviewVideoTemporary",
            display_name="Preview Video",
            search_aliases=[
                "preview video",
                "temporary video",
                "video preview",
                "preview video temporary",
            ],
            category="video",
            essentials_category="Basics",
            description=(
                "Shows a playable video preview using ComfyUI's temporary folder. "
                "Nothing is saved to the output directory."
            ),
            inputs=[
                io.Video.Input("video", tooltip="The video to preview."),
                io.Boolean.Input(
                    "include_workflow_metadata",
                    default=True,
                    tooltip=(
                        "Embed the workflow in the preview file. A video saved from "
                        "the preview's right-click menu can then restore the workflow "
                        "when dragged into ComfyUI with Video Helper Suite installed."
                    ),
                ),
                io.Combo.Input(
                    "format",
                    options=Types.VideoContainer.as_input(),
                    default="auto",
                    tooltip="Temporary preview container format.",
                ),
                io.DynamicCombo.Input(
                    "codec",
                    options=[
                        io.DynamicCombo.Option("auto", []),
                        io.DynamicCombo.Option(
                            "h264",
                            [
                                io.DynamicCombo.Input(
                                    "encoding",
                                    display_name="encoding mode",
                                    options=[
                                        io.DynamicCombo.Option("auto", []),
                                        io.DynamicCombo.Option(
                                            "re-encode",
                                            [
                                                io.Float.Input(
                                                    "crf",
                                                    default=23.0,
                                                    min=0.0,
                                                    max=51.0,
                                                    step=1.0,
                                                    tooltip="Lower values improve preview quality but use more temporary disk space.",
                                                )
                                            ],
                                        ),
                                    ],
                                    optional=True,
                                )
                            ],
                        ),
                    ],
                    tooltip="The codec used for the temporary preview.",
                ),
                io.String.Input(
                    "filename",
                    default="ComfyUI_preview",
                    tooltip=(
                        "Filename used for the temporary preview and suggested when "
                        "saving the video from the preview menu. A counter and the "
                        "container extension are added automatically."
                    ),
                ),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
            outputs=[io.Video.Output("video")],
        )

    @classmethod
    def execute(
        cls,
        video: Input.Video,
        include_workflow_metadata: bool,
        format: str,
        codec: io.DynamicCombo.Type,
        filename: str = "ComfyUI_preview",
    ) -> io.NodeOutput:
        codec_name = codec["codec"]
        encoding = codec.get("encoding") or {}
        width, height = video.get_dimensions()
        video_info = _format_video_info(video, width, height)
        temp_dir = folder_paths.get_temp_directory()
        safe_filename = _sanitize_filename(filename)
        full_folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
            f"preview_video/{safe_filename}",
            temp_dir,
            width,
            height,
        )
        file = f"{filename}_{counter:05}_.{Types.VideoContainer.get_extension(format)}"
        metadata = None
        if include_workflow_metadata and not args.disable_metadata:
            vhs_comment = {}

            if cls.hidden.extra_pnginfo is not None:
                vhs_comment.update(cls.hidden.extra_pnginfo)

            if cls.hidden.prompt is not None:
                # VHS historically stores the API prompt as a JSON string.
                vhs_comment["prompt"] = json.dumps(cls.hidden.prompt)

            metadata = vhs_comment

        output_path = os.path.join(full_folder, file)
        if metadata is None:
            video.save_to(
                output_path,
                format=Types.VideoContainer(format),
                codec=codec_name,
                metadata=None,
                crf=encoding.get("crf"),
            )
        else:
            temp_path = os.path.join(
                temp_dir,
                f"preview_video_metadata_{uuid.uuid4().hex}.mp4",
            )
            try:
                video.save_to(
                    temp_path,
                    format=Types.VideoContainer(format),
                    codec=codec_name,
                    metadata=None,
                    crf=encoding.get("crf"),
                )
                _remux_with_vhs_comment(temp_path, output_path, metadata)
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        preview = _PreviewVideoWithInfo(
            [ui.SavedResult(file, subfolder, io.FolderType.temp)],
            video_info,
            file,
        )

        return io.NodeOutput(
            video,
            ui=preview,
        )


class PreviewVideoExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [PreviewVideoTemporary]


async def comfy_entrypoint() -> PreviewVideoExtension:
    return PreviewVideoExtension()


WEB_DIRECTORY = "./web"

__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
