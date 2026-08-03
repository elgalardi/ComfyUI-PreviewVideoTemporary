import json
import os
import uuid

import av
import folder_paths
from comfy_api.latest import ComfyExtension, Input, Types, io, ui
from comfy.cli_args import args
from typing_extensions import override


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
    ) -> io.NodeOutput:
        codec_name = codec["codec"]
        encoding = codec.get("encoding") or {}
        width, height = video.get_dimensions()
        temp_dir = folder_paths.get_temp_directory()
        full_folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
            "preview_video/ComfyUI_preview",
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

        return io.NodeOutput(
            video,
            ui=ui.PreviewVideo(
                [ui.SavedResult(file, subfolder, io.FolderType.temp)]
            ),
        )


class PreviewVideoExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [PreviewVideoTemporary]


async def comfy_entrypoint() -> PreviewVideoExtension:
    return PreviewVideoExtension()


__all__ = ["comfy_entrypoint"]
