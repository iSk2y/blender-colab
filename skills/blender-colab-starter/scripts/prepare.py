"""Open in Blender's Text Editor and press Run, or use Blender -b ... -P prepare.py."""

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

import bpy

LIMIT = 64 * 1024 * 1024
VERSION = (4, 5, 9)
# Blender serializes the entire fixed-size path field, even bytes after the
# terminating NUL. Overwrite the previous path before assigning a shorter one.
PATH_FILL = "_" * 1023


def require(condition, message):
    if not condition:
        raise ValueError(message)


def image_blocks():
    return [i for i in bpy.data.images if i.type not in {"RENDER_RESULT", "COMPOSITING"}]


def used_in_scene(image, scene, users):
    # A material with a fake user can retain an image outside the exported scene.
    pending = [image]
    seen = set()
    while pending:
        block = pending.pop()
        if block == scene or block == scene.collection:
            return True
        if block not in seen:
            seen.add(block)
            pending.extend(users.get(block, ()))
    return False


def strip_png_metadata(raw):
    # Keep the encoded pixels, palette, transparency and colour profile unchanged.
    clean = bytearray(raw[:8])
    offset = 8
    while offset + 12 <= len(raw):
        kind = raw[offset + 4 : offset + 8]
        end = offset + 12 + int.from_bytes(raw[offset : offset + 4], "big")
        require(end <= len(raw) and kind != b"acTL", "不支持损坏的 PNG 或动画 PNG。")
        if kind not in (b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"):
            clean.extend(raw[offset:end])
        if kind == b"IEND":
            return bytes(clean)
        offset = end
    raise ValueError("PNG 缺失结尾。")


def texture_id(img):
    raw = img.packed_file.data
    suffix = "png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else "jpg"
    require(suffix == "png" or raw.startswith(b"\xff\xd8\xff"), "只接受 PNG 或 JPEG 原图。")
    if suffix == "png":
        raw = strip_png_metadata(raw)
    else:
        require(
            not any(
                tag in raw
                for tag in (
                    b"Exif\x00\x00",
                    b"http://ns.adobe.com/",
                    b"<x:xmpmeta",
                    b"Photoshop 3.0",
                )
            ),
            "JPEG 检测到 EXIF 或 XMP 等元数据。请先在副本中清除。",
        )
    return hashlib.sha256(raw).hexdigest(), suffix, raw


def inspect_textures(enabled, exported):
    images = image_blocks()
    require(not images or enabled, "检测到图片。请先在副本打包资源，核对隐私后明确允许贴图。")
    require(not enabled or images, "未检测到图片，请选普通工程模式。")
    require(len(images) <= 16, "每个工程最多 16 张贴图。")
    inventory = []
    total = pixels = 0
    for img in images:
        require(
            img.source == "FILE"
            and img.type == "IMAGE"
            and not img.is_multiview
            and not img.is_dirty
            and img.users > int(img.use_fake_user)
            and len(img.packed_files) == 1
            and img.packed_file,
            "请移除闲置图片，并保存、打包单幅静态贴图。不支持外链、序列、UDIM 和多视图。",
        )
        total += img.packed_file.size
        require(
            img.packed_file.size <= 8 * 1024**2 and total <= 32 * 1024**2,
            "贴图每张最多 8 MiB，合计最多 32 MiB。",
        )
        digest, ext, clean = texture_id(img)
        width, height = img.size
        pixels += width * height
        require(
            img.file_format in ("PNG", "JPEG")
            and 1 <= min(width, height)
            and max(width, height) <= 4096
            and pixels <= 32 * 1024**2,
            "仅支持可读的静态 PNG/JPEG，单边至多 4096，合计至多 33554432 像素。",
        )
        if exported:
            require(
                clean == img.packed_file.data
                and img.filepath_raw == img.packed_files[0].filepath == f"//tex/{digest}.{ext}",
                "贴图路径与打包信息不符。",
            )
        inventory.append([digest, width, height])
    return sorted(inventory)


@contextmanager
def neutral_paths(images):
    # Never unpack, reload, search the disk or save the source .blend.
    restore = []
    try:
        for img in images:
            digest, ext, clean = texture_id(img)
            raw = img.packed_file.data
            restore.append((img, img.name, img.filepath_raw, img.packed_files[0].filepath, raw))
            if raw != clean:
                img.pack(data=clean, data_len=len(clean))
            img.name = ("Texture-" + digest).ljust(63, "_")[:63]
            img.name = "Texture-" + digest[:16]
            img.filepath_raw = img.packed_files[0].filepath = PATH_FILL
            img.filepath_raw = img.packed_files[0].filepath = f"//tex/{digest}.{ext}"
        yield
    finally:
        for img, name, path, packed_path, raw in reversed(restore):
            if img.packed_file.data != raw:
                img.pack(data=raw, data_len=len(raw))
            img.filepath_raw = path
            img.packed_files[0].filepath = packed_path
            img.name = name


def inspect_scene(scene, allowed_text=None, textures=False, exported=False):
    """Conservative starter subset. Never treat a Blender file as untrusted input."""
    data = bpy.data
    require(
        bpy.app.version[:3] == VERSION and data.version[:2] <= (4, 5),
        "请用 Blender 4.5.9 LTS 和兼容的工程副本。",
    )
    require(
        len(data.scenes) == 1 and scene.camera and scene.camera.type == "CAMERA",
        "请保留单个场景，并设置一台活动相机。",
    )
    r = scene.render
    require(
        not r.use_border and not r.use_multiview and r.pixel_aspect_x == r.pixel_aspect_y,
        "请用方形像素、单视图、完整画幅。",
    )
    require(
        not scene.use_nodes and not (scene.sequence_editor and scene.sequence_editor.strips_all),
        "请在副本中移除合成器和视频序列。",
    )
    require(
        not any((data.libraries, data.movieclips, data.volumes, data.cache_files, data.sounds)),
        "请移除外链、影片、音轨、体积和外部缓存。",
    )
    require(
        not any(t != allowed_text for t in data.texts),
        "请移除工程内的脚本和文本，只保留当前的 prepare.py。",
    )
    inventory = inspect_textures(textures, exported)
    require(
        not any(f.filepath and not f.filepath.startswith("<") for f in data.fonts),
        "外部字体请转为几何体后移除。",
    )
    require(
        not any(
            n.type in {"SCRIPT", "OUTPUT_FILE", "SIMULATION_OUTPUT", "BAKE", "TEX_ENVIRONMENT"}
            for g in data.node_groups
            for n in g.nodes
        ),
        "请移除环境贴图、脚本节点、文件输出和模拟缓存。",
    )
    require(
        not scene.rigidbody_world
        and not data.particles
        and not any(
            m.type
            in {
                "CLOTH",
                "DYNAMIC_PAINT",
                "FLUID",
                "SOFT_BODY",
                "MESH_CACHE",
                "MESH_SEQUENCE_CACHE",
                "OCEAN",
            }
            for o in scene.objects
            for m in o.modifiers
        ),
        "请把依赖模拟和缓存的动作转成普通关键帧，移除缓存。",
    )
    users = data.user_map()
    if inventory:
        require(
            all(used_in_scene(img, scene, users) for img in image_blocks()),
            "有贴图只被场景外的数据块引用。请在工程副本中清理闲置材质或物体，再重新导出。",
        )
    for block in users:
        anim = getattr(block, "animation_data", None)
        require(not (anim and anim.drivers), "此预览暂不支持驱动器。请在副本上烘焙关键帧。")
        tree = getattr(block, "node_tree", None)
        require(
            not tree
            or not any(n.type in {"SCRIPT", "OUTPUT_FILE", "TEX_ENVIRONMENT"} for n in tree.nodes),
            "请先移除环境贴图、脚本节点或文件输出节点。",
        )
    require(1 <= r.fps / r.fps_base <= 120, "预览支持 1 到 120 fps。")
    require(
        max(r.resolution_x, r.resolution_y) <= 10 * min(r.resolution_x, r.resolution_y),
        "预览画幅请限制在 10:1 到 1:10。",
    )
    return {
        **({"textures": inventory} if inventory else {}),
        "first": scene.frame_start,
        "last": scene.frame_end,
        "width": r.resolution_x,
        "height": r.resolution_y,
        "fps": round(r.fps / r.fps_base, 6),
        "view": scene.view_settings.view_transform,
    }


def export_scene(textures=False):
    scene = bpy.context.scene
    require(bpy.data.filepath, "请先把可信的工程副本另存到可写的本地目录。")
    origin = Path(bpy.data.filepath).resolve()
    require(origin.stat().st_size <= LIMIT, "工程超过 64 MiB，请先精简副本。")
    require(shutil.disk_usage(origin.parent).free > 512 * 1024**2, "本地可用空间不足 512 MiB。")
    active = getattr(bpy.context.space_data, "text", None)
    info = inspect_scene(scene, active, textures=textures)
    with tempfile.TemporaryDirectory(dir=origin.parent) as scratch:
        path = Path(scratch) / "scene.blend"
        previous = scene.render.filepath
        try:
            scene.render.filepath = PATH_FILL
            scene.render.filepath = "//preview"
            with neutral_paths(image_blocks()):
                bpy.data.libraries.write(str(path), {scene}, path_remap="NONE", compress=False)
        finally:
            scene.render.filepath = previous
        require(path.stat().st_size <= LIMIT, "展开后的工程超过 64 MiB，请精简。")
        content = path.read_bytes()
    require(content.startswith(b"BLENDER"), "渲染副本写入失败。")
    require(
        not re.search(
            rb"(?i)/Users/|/home/|[A-Z]:[\\/]Users[\\/]|-----BEGIN [A-Z ]*PRIVATE KEY", content
        )
        and os.fsencode(str(origin)) not in content,
        "检测到本机路径或敏感标记，请检查副本。",
    )
    digest = hashlib.sha256(content).hexdigest()
    manifest = {"version": 1, "sha256": digest, "scene": info}
    dest = origin.parent / ("colab-input-" + digest[:12] + ".zip")
    require(not os.path.lexists(dest), "同名包已存在。请检查已有包或换一个空文件夹。")
    with zipfile.ZipFile(dest, "x", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("scene.blend", content)
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
    return dest, info


def run_export(textures=False):
    try:
        path, info = export_scene(textures=textures)
        lines = [
            path.name,
            f"可选帧 {info['first']} – {info['last']}，保存在工程旁。",
            f"贴图 {len(info.get('textures', []))} 张。请选择 "
            + ("textured" if textures else "project"),
            "请核对画面、文字、物体名、图片元数据和授权。未上传任何文件。",
        ]
    except Exception as exc:
        if bpy.app.background:
            raise
        lines = ["未导出，请检查工程副本。", str(exc)[:150]]
    print(" | ".join(lines))
    if not bpy.app.background:

        def draw(popup, context):
            for line in lines:
                popup.layout.label(text=line)

        bpy.context.window_manager.popup_menu(draw, title="Blender Colab Starter")


class BC_OT_Confirm(bpy.types.Operator):
    bl_idname = "wm.blender_colab_packed"
    bl_label = "本地导出含贴图副本"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self,
            event,
            title="确认包含已打包的贴图？",
            message="仅供本地核对。原图可能含私人信息，请先检查素材与授权。",
            confirm_text="允许导出内嵌贴图",
        )

    def execute(self, context):
        run_export(textures=True)
        return {"FINISHED"}


if __name__ == "__main__":
    if bpy.app.background:
        args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
        require(args in ([], ["--textures"]), "仅支持可选参数 --textures。")
        run_export(textures=bool(args))
    elif image_blocks():
        bpy.utils.register_class(BC_OT_Confirm)
        bpy.ops.wm.blender_colab_packed("INVOKE_DEFAULT")
    else:
        run_export()
