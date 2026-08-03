import os

import folder_paths
from comfy_api.latest import ComfyExtension, Input, Types, io, ui
from typing_extensions import override


class PreviewVideoTemporary(io.ComfyNode):
    """Encode a VIDEO for the UI without placing it in the output folder."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PreviewVideoTemporary",
            display_name="Preview Video (Temporary)",
            search_aliases=["preview video", "temporary video", "video preview"],
            category="video",
            essentials_category="Basics",
            description=(
                "Shows a playable video preview using ComfyUI's temporary folder. "
                "Nothing is saved to the output directory."
            ),
            inputs=[
                io.Video.Input("video", tooltip="The video to preview."),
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
            is_output_node=True,
            outputs=[io.Video.Output("video")],
        )

    @classmethod
    def execute(
        cls,
        video: Input.Video,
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
        video.save_to(
            os.path.join(full_folder, file),
            format=Types.VideoContainer(format),
            codec=codec_name,
            metadata=None,
            crf=encoding.get("crf"),
        )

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
