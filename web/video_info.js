import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { applyTextReplacements } from "../../scripts/utils.js";

const NODE_ID = "PreviewVideoTemporary";
const INFO_HEIGHT = 22;
const MIN_PREVIEW_HEIGHT = 24;
const INITIAL_PREVIEW_HEIGHT = 180;
const MAX_INITIAL_PREVIEW_HEIGHT = 480;

function firstValue(value) {
    return Array.isArray(value) ? value[0] : value;
}

function getWidgetElement(widget) {
    return (
        widget?.element ??
        widget?.inputEl ??
        widget?.el ??
        widget?.parentEl ??
        null
    );
}

function isVideoPreviewWidget(widget) {
    const element = getWidgetElement(widget);
    const identity = `${widget?.name ?? ""} ${widget?.type ?? ""}`.toLowerCase();
    return (
        identity.includes("video") ||
        element?.tagName === "VIDEO" ||
        Boolean(element?.querySelector?.("video"))
    );
}

function refreshFirstVideoLayout(node, video) {
    if (!node.previewVideoLayoutPending || !video) return;

    const refresh = () => {
        if (
            !node.previewVideoLayoutPending ||
            !video.videoWidth ||
            !video.videoHeight
        ) return;
        node.previewVideoLayoutPending = false;
        node.previewVideoHasLaidOut = true;

        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                const width = Number(node.size?.[0]) || 320;
                const currentHeight = Number(node.size?.[1]) || 0;
                const availableWidth = Math.max(1, width - 16);
                const aspectHeight =
                    availableWidth * video.videoHeight / video.videoWidth;
                const previewHeight = Math.min(
                    MAX_INITIAL_PREVIEW_HEIGHT,
                    Math.max(INITIAL_PREVIEW_HEIGHT, aspectHeight),
                );

                const videoWidget = (node.widgets ?? []).find((widget) => {
                    if (widget === node.previewVideoInfoWidget) return false;
                    const element = getWidgetElement(widget);
                    return (
                        element === video ||
                        element?.querySelector?.("video") === video
                    );
                });
                const widgetTop = Number(videoWidget?.last_y);
                const targetFromWidget = Number.isFinite(widgetTop)
                    ? widgetTop + previewHeight + INFO_HEIGHT + 12
                    : currentHeight + previewHeight;

                node.setSize([width, Math.max(currentHeight, targetFromWidget)]);
                node.onResize?.(node.size);
                node.graph?.setDirtyCanvas(true, true);
            });
        });
    };

    if (!video.previewVideoMetadataListener) {
        video.previewVideoMetadataListener = true;
        video.addEventListener("loadedmetadata", refresh);
        video.addEventListener("loadeddata", refresh);
        video.addEventListener("canplay", refresh);
    }
    if (video.readyState >= HTMLMediaElement.HAVE_METADATA) refresh();
}

function relaxPreviewMinimum(node) {
    for (const widget of node.widgets ?? []) {
        if (widget === node.previewVideoInfoWidget || !isVideoPreviewWidget(widget)) {
            continue;
        }

        const element = getWidgetElement(widget);
        if (element?.style) {
            element.style.minHeight = "0";
            element.style.overflow = "hidden";
        }

        const video = element?.tagName === "VIDEO"
            ? element
            : element?.querySelector?.("video");
        if (video?.style) {
            video.style.minHeight = "0";
            video.style.maxHeight = "100%";
            video.style.objectFit = "contain";
        }
        refreshFirstVideoLayout(node, video);

        if (widget.options) {
            widget.options.getMinHeight = () => MIN_PREVIEW_HEIGHT;
        }

        if (
            typeof widget.computeLayoutSize === "function" &&
            !widget.previewVideoOriginalComputeLayoutSize
        ) {
            widget.previewVideoOriginalComputeLayoutSize = widget.computeLayoutSize;
            widget.computeLayoutSize = function () {
                const size = this.previewVideoOriginalComputeLayoutSize(...arguments);
                return { ...size, minHeight: MIN_PREVIEW_HEIGHT };
            };
        }
    }
}

function routePreviewThroughNamedEndpoint(node) {
    for (const widget of node.widgets ?? []) {
        if (!isVideoPreviewWidget(widget)) continue;
        const element = getWidgetElement(widget);
        const video = element?.tagName === "VIDEO"
            ? element
            : element?.querySelector?.("video");
        if (!video?.src) continue;

        let source;
        try {
            source = new URL(video.src, window.location.href);
        } catch {
            continue;
        }
        if (
            source.pathname.endsWith("/preview-video/view") ||
            !source.pathname.endsWith("/view") ||
            source.searchParams.get("type") !== "temp" ||
            !source.searchParams.get("subfolder")?.startsWith("preview_video")
        ) {
            continue;
        }

        video.src = api.apiURL(`/preview-video/view?${source.searchParams}`);
    }
}

function downloadPreview(node) {
    const media = node.previewVideoMedia;
    if (!media?.filename) return;

    const url = api.apiURL(
        `/view?${new URLSearchParams({
            filename: media.filename,
            subfolder: media.subfolder ?? "",
            type: media.type ?? "temp",
        })}`,
    );
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = node.previewVideoDownloadName || media.filename;
    document.body.append(anchor);
    anchor.click();
    requestAnimationFrame(() => anchor.remove());
}

app.registerExtension({
    name: "elgalardi.PreviewVideo.Info",

    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== NODE_ID) return;

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const result = onNodeCreated?.apply(this, arguments);

            const element = document.createElement("div");
            element.textContent = "Video information will appear after execution";
            Object.assign(element.style, {
                alignItems: "center",
                boxSizing: "border-box",
                color: "var(--fg-color, #aaa)",
                display: "none",
                fontFamily: "system-ui, sans-serif",
                fontSize: "11px",
                height: `${INFO_HEIGHT}px`,
                justifyContent: "center",
                lineHeight: `${INFO_HEIGHT}px`,
                overflow: "hidden",
                padding: "0 6px",
                textAlign: "center",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                width: "100%",
            });

            this.previewVideoInfoElement = element;
            this.previewVideoHasLaidOut = false;
            this.previewVideoInfoWidget = this.addDOMWidget(
                "video_info",
                "preview_video_info",
                element,
                {
                    serialize: false,
                    getMinHeight: () => 0,
                    getMaxHeight: () => INFO_HEIGHT,
                },
            );

            const filenameWidget = this.widgets?.find(
                (widget) => widget.name === "filename",
            );
            if (filenameWidget) {
                filenameWidget.serializeValue = () =>
                    applyTextReplacements(app, filenameWidget.value);
            }

            return result;
        };

        const onExecuted = nodeType.prototype.onExecuted;
        nodeType.prototype.onExecuted = function (message) {
            const result = onExecuted?.apply(this, arguments);
            const info = firstValue(message?.video_info);
            const media = firstValue(message?.video);
            const downloadName = firstValue(message?.preview_video_download_name);

            if (media) this.previewVideoMedia = media;
            if (downloadName) this.previewVideoDownloadName = downloadName;
            this.previewVideoLayoutPending = !this.previewVideoHasLaidOut;

            if (info && this.previewVideoInfoElement) {
                this.previewVideoInfoElement.textContent = info;
                this.previewVideoInfoElement.title = info;
                this.previewVideoInfoElement.style.display = "flex";

                const widget = this.previewVideoInfoWidget;
                const index = this.widgets?.indexOf(widget) ?? -1;
                if (index >= 0 && index !== this.widgets.length - 1) {
                    this.widgets.splice(index, 1);
                    this.widgets.push(widget);
                }

                relaxPreviewMinimum(this);
                routePreviewThroughNamedEndpoint(this);
                this.graph?.setDirtyCanvas(true, true);
            }

            return result;
        };

        const getExtraMenuOptions = nodeType.prototype.getExtraMenuOptions;
        nodeType.prototype.getExtraMenuOptions = function (_, options) {
            const result = getExtraMenuOptions?.apply(this, arguments);
            if (this.previewVideoMedia?.filename) {
                options.unshift({
                    content: "Save video",
                    callback: () => downloadPreview(this),
                });
            }
            return result;
        };

        const onDrawBackground = nodeType.prototype.onDrawBackground;
        nodeType.prototype.onDrawBackground = function () {
            const result = onDrawBackground?.apply(this, arguments);
            // The native preview widget is created lazily after execution.
            relaxPreviewMinimum(this);
            routePreviewThroughNamedEndpoint(this);
            return result;
        };
    },
});
