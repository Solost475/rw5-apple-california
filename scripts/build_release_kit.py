import math
import shutil
import zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import build_watchface as bw

ROOT = bw.ROOT
REL_DIR = ROOT / "release_bandbbs"
OUT_BIN_DIR = ROOT / "project/AppleCaliforniaRW5/output"

SF_BOLD = str(bw.SF_DISPLAY_BOLD)
SF_SEMI = str(bw.SF_ROUNDED_SEMIBOLD)
CJK_PATH = str(bw.CJK_FONT_PATH)


def cjk(size: int, weight: int = 600) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(CJK_PATH, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def make_watch_mockup(screen_rgba: Image.Image, target_h: int, frame_tone: str = "silver") -> Image.Image:
    """
    Wrap a 432x514 RW5 watchface RGBA image inside a sleek brushed-aluminum Redmi Watch 5 chassis
    with realistic narrow 2mm black bezel, subtle metallic edge sheen, crown on right, and soft shadow.
    """
    sw, sh = 432, 514
    bezel_blk = 14        # ultra-narrow 2mm black glass border
    metal_w = 13          # brushed metallic outer body
    crown_w = 18
    pad = 44              # soft shadow space

    body_w = sw + (bezel_blk + metal_w) * 2
    body_h = sh + (bezel_blk + metal_w) * 2
    cw = body_w + pad * 2 + crown_w
    ch = body_h + pad * 2

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    bx0, by0 = pad, pad
    bx1, by1 = pad + body_w, pad + body_h
    r_outer = 103 + bezel_blk + metal_w
    r_inner = 103 + bezel_blk

    # 1. Soft drop shadow underneath body
    sh_im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(sh_im).rounded_rectangle([bx0 + 4, by0 + 16, bx1 + 4, by1 + 22], radius=r_outer, fill=(0, 0, 0, 175))
    sh_im = sh_im.filter(ImageFilter.GaussianBlur(radius=20))
    canvas.alpha_composite(sh_im)

    # 2. Stainless steel rotary crown on upper-right (Redmi Watch 5 signature crown)
    cr_y0 = by0 + int(body_h * 0.25)
    cr_y1 = by0 + int(body_h * 0.43)
    cr_x0 = bx1 - 4
    cr_x1 = bx1 + crown_w - 2
    crown_im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    cd = ImageDraw.Draw(crown_im)
    if frame_tone == "silver":
        c_base, c_hi, c_lo = (165, 168, 176, 255), (222, 226, 234, 255), (96, 100, 108, 255)
    else:
        c_base, c_hi, c_lo = (68, 70, 76, 255), (112, 116, 124, 255), (36, 38, 42, 255)
    cd.rounded_rectangle([cr_x0, cr_y0, cr_x1, cr_y1], radius=7, fill=c_base)
    # Knurling ridges on crown
    for yy in range(cr_y0 + 7, cr_y1 - 6, 7):
        cd.line([(cr_x0 + 5, yy), (cr_x1 - 2, yy)], fill=c_lo, width=2)
        cd.line([(cr_x0 + 5, yy + 2), (cr_x1 - 2, yy + 2)], fill=c_hi, width=1)
    canvas.alpha_composite(crown_im)

    # 3. Metallic outer watch case with vertical brushed gradient
    case_mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(case_mask).rounded_rectangle([bx0, by0, bx1, by1], radius=r_outer, fill=255)
    grad = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(by0, by1 + 1):
        t = (y - by0) / max(1, (by1 - by0))
        # Subtle metallic highlight wave
        wave = 0.5 + 0.5 * math.sin(t * math.pi * 2.2 - 0.6)
        if frame_tone == "silver":
            v = int(128 + 78 * wave)
            col = (v, v + 2, min(255, v + 7), 255)
        else:
            v = int(46 + 44 * wave)
            col = (v, v + 1, v + 4, 255)
        gd.line([(bx0, y), (bx1, y)], fill=col)
    case_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    case_layer.paste(grad, (0, 0), case_mask)
    # Crisp outer rim bevel highlight
    ImageDraw.Draw(case_layer).rounded_rectangle(
        [bx0 + 1, by0 + 1, bx1 - 1, by1 - 1],
        radius=r_outer - 1,
        outline=(235, 238, 245, 130) if frame_tone == "silver" else (140, 145, 155, 100),
        width=2,
    )
    canvas.alpha_composite(case_layer)

    # 4. Pure black glossy glass bezel
    glass = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(glass).rounded_rectangle(
        [bx0 + metal_w, by0 + metal_w, bx1 - metal_w, by1 - metal_w],
        radius=r_inner,
        fill=(6, 7, 9, 255),
    )
    canvas.alpha_composite(glass)

    # 5. Paste 432x514 watchface screen
    sx = bx0 + metal_w + bezel_blk
    sy = by0 + metal_w + bezel_blk
    canvas.alpha_composite(screen_rgba.convert("RGBA"), (sx, sy))

    # 6. Ultra-subtle glass sheen arc on top-left corner of glass
    sheen = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).rounded_rectangle(
        [bx0 + metal_w + 1, by0 + metal_w + 1, bx1 - metal_w - 1, by1 - metal_w - 1],
        radius=r_inner - 1,
        outline=(255, 255, 255, 36),
        width=2,
    )
    canvas.alpha_composite(sheen)

    scale = target_h / ch
    tw = max(1, int(round(cw * scale)))
    return canvas.resize((tw, target_h), Image.Resampling.LANCZOS)


def make_radial_bg(w: int, h: int, center_xy: tuple[float, float], inner_rgb: tuple[int, int, int], outer_rgb: tuple[int, int, int]) -> Image.Image:
    """Fast smooth radial studio backdrop (computed at 1/4 res then bicubic upscaled)."""
    sw, sh = w // 4, h // 4
    im = Image.new("RGB", (sw, sh), outer_rgb)
    px = im.load()
    cx, cy = center_xy[0] / 4.0, center_xy[1] / 4.0
    max_d = math.hypot(sw, sh) * 0.72
    for y in range(sh):
        for x in range(sw):
            t = min(1.0, math.hypot(x - cx, y - cy) / max_d)
            t = t * t * (3 - 2 * t)
            r = int(inner_rgb[0] + (outer_rgb[0] - inner_rgb[0]) * t)
            g = int(inner_rgb[1] + (outer_rgb[1] - inner_rgb[1]) * t)
            b = int(inner_rgb[2] + (outer_rgb[2] - inner_rgb[2]) * t)
            px[x, y] = (r, g, b)
    return im.resize((w, h), Image.Resampling.BICUBIC).convert("RGBA")


def draw_badge(canvas: Image.Image, x: int, y: int, text: str, font: ImageFont.FreeTypeFont, bg=(34, 38, 46, 210), border=(84, 92, 108, 170), fg=(235, 239, 246, 255)) -> int:
    tmp = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(tmp)
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 20, 11
    bw_p = tw + pad_x * 2
    bh_p = th + pad_y * 2
    draw.rounded_rectangle([x, y, x + bw_p, y + bh_p], radius=bh_p // 2, fill=bg, outline=border, width=2)
    draw.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=font, fill=fg)
    canvas.alpha_composite(tmp)
    return x + bw_p


def build_winter_large_preview() -> Image.Image:
    """Render a crisp 432x514 winter (-19C, 42%, blue lock, 12:54) preview directly from compiled Large assets."""
    import build_watchface_large as bwl
    img_dir = ROOT / "project/AppleCaliforniaRW5_Large/images"
    sim = Image.open(img_dir / "bg_dial.png").convert("RGBA")
    sim.alpha_composite(Image.open(img_dir / "batt_arc_bg.png").convert("RGBA"), (0, 0))
    batt_42 = bw.draw_smooth_arc_rgba(
        (216, 257), 216.0, 257.0, radius=210.0, line_width=13.0, start_deg=300.0, end_deg=300.0 + 0.42 * 47.0, color=(184, 184, 186, 255)
    )
    sim.alpha_composite(batt_42, (0, 0))
    sim.alpha_composite(Image.open(img_dir / "batt_042.png").convert("RGBA"), (10, 14))
    sim.alpha_composite(Image.open(img_dir / "lock_on.png").convert("RGBA"), (199, 26))
    bw.render_rotated_num_widget(sim, img_dir, "-19", 314, 54, "tc", 23, 40, -1, 2, 3, 33.0, "tc_deg.png")
    bw.render_rotated_num_widget(sim, img_dir, "-20", 237, 43, "tmm", 13, 23, -1, 2, 3, 12.0)
    bw.render_rotated_num_widget(sim, img_dir, "-10", 397, 130, "tmm", 13, 23, -1, 0, 3, 56.0)
    sim.alpha_composite(Image.open(img_dir / "cal_15.png").convert("RGBA"), (26, 374))
    sim.alpha_composite(Image.open(img_dir / "wk_2.png").convert("RGBA"), (24, 414))
    for rname in ("ring_cal", "ring_step", "ring_stand"):
        sim.alpha_composite(Image.open(img_dir / f"{rname}_bg.png").convert("RGBA"), (339, 433))

    # Build hands at R=193
    bw.R_DIAL = bwl.R_DIAL
    hands = bw.build_official_watchos_hands()
    for key, ang in [("hour", 27.25), ("minute", 327.0), ("second", 180.0)]:
        him, rx, ry = hands[key]
        side = max(him.width, him.height, rx, ry) * 2 + 16
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        half = side // 2
        sq.alpha_composite(him, (half - rx, half - ry))
        rot = sq.rotate(-ang, resample=Image.Resampling.BICUBIC)
        sim.alpha_composite(rot, (216 - half, 257 - half))

    mask_rr = Image.new("L", (432, 514), 0)
    ImageDraw.Draw(mask_rr).rounded_rectangle([0, 0, 431, 513], radius=103, fill=255)
    out = Image.new("RGBA", (432, 514), (0, 0, 0, 0))
    out.paste(sim, (0, 0), mask_rr)
    return out


def build_release_kit():
    if REL_DIR.exists():
        shutil.rmtree(REL_DIR)
    REL_DIR.mkdir(parents=True, exist_ok=True)

    prev_large = Image.open(ROOT / "project/AppleCaliforniaRW5_Large/images/preview.png").convert("RGBA")
    prev_large_aod = Image.open(ROOT / "project/AppleCaliforniaRW5_Large/AOD/images/preview.png").convert("RGBA")
    prev_std = Image.open(ROOT / "project/AppleCaliforniaRW5/images/preview.png").convert("RGBA")
    prev_winter = build_winter_large_preview()

    # Clean native 432x514 previews
    prev_large.save(REL_DIR / "04_preview_large_432x514.png", optimize=True)
    prev_large_aod.save(REL_DIR / "05_preview_aod_432x514.png", optimize=True)

    # ------------------------------------------------------------------
    # 1. BandBBS / AstroBox 512x512 Square Resource Icon
    # ------------------------------------------------------------------
    icon_bg = make_radial_bg(512, 512, (256, 220), (42, 46, 56), (14, 16, 20))
    watch_icon = make_watch_mockup(prev_large, target_h=456, frame_tone="silver")
    icon_bg.alpha_composite(watch_icon, ((512 - watch_icon.width) // 2 + 4, (512 - watch_icon.height) // 2 + 4))
    icon_bg.convert("RGB").save(REL_DIR / "01_resource_icon_512x512.png", optimize=True)
    print("Created 01_resource_icon_512x512.png")

    # ------------------------------------------------------------------
    # 2. BandBBS 1600x900 Hero Cover Banner
    # ------------------------------------------------------------------
    banner = make_radial_bg(1600, 900, (1120, 440), (40, 46, 58), (11, 13, 17))
    # Subtle soft white glow behind center hero watch
    glow = Image.new("RGBA", (1600, 900), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([830, 120, 1460, 750], fill=(220, 232, 255, 22))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=70))
    banner.alpha_composite(glow)

    # Left typography column
    f_kicker = cjk(22, weight=650)
    f_title = cjk(64, weight=700)
    f_sub = cjk(28, weight=500)
    f_badge = cjk(22, weight=600)
    f_foot = cjk(20, weight=450)

    lx = 86
    # Translucent glass kicker pill (uses CJK font so '标准版' renders crisply!)
    draw_badge(banner, lx, 150, "Redmi Watch 5 标准版  ·  xmrw5  ·  432×514", f_kicker, bg=(24, 132, 255, 42), border=(72, 168, 255, 165), fg=(156, 212, 255, 255))
    bd = ImageDraw.Draw(banner)
    bd.text((lx, 234), "Apple Watch", font=ImageFont.truetype(SF_BOLD, 66), fill=(248, 250, 254, 255))
    bd.text((lx, 314), "加州圆形表盘", font=f_title, fill=(248, 250, 254, 255))
    bd.text((lx, 412), "苹果官方正视图像素级测绘 · 满屏高精复刻", font=f_sub, fill=(176, 184, 198, 255))

    # Feature badges (2x2 clean glass grid)
    x_next = draw_badge(banner, lx, 500, "30fps 顺滑扫秒", f_badge)
    draw_badge(banner, x_next + 16, 500, "四角点击直达", f_badge)
    x_next2 = draw_badge(banner, lx, 568, "大盘 / 标准 双尺寸", f_badge)
    draw_badge(banner, x_next2 + 16, 568, "纯黑 OLED 息屏", f_badge)

    # Subtle bottom spec bar
    bd = ImageDraw.Draw(banner)
    bd.line([(lx, 672), (620, 672)], fill=(58, 64, 76, 200), width=2)
    bd.text((lx, 696), "SF-Compact-Display 原版字体  ·  60 格胶囊刻度  ·  低温兼容", font=f_foot, fill=(138, 146, 162, 255))
    bd.text((lx, 736), "支持 AstroBox 一键同步  ·  免费学习交流分享", font=f_foot, fill=(112, 120, 136, 255))

    # Right 3-watch showcase (cleanly fanned so Winter, Hero Large, and AOD all shine!)
    w_win = make_watch_mockup(prev_winter, target_h=520, frame_tone="silver")
    w_aod = make_watch_mockup(prev_large_aod, target_h=520, frame_tone="dark")
    w_hero = make_watch_mockup(prev_large, target_h=650, frame_tone="silver")

    banner.alpha_composite(w_win, (674, 218))
    banner.alpha_composite(w_aod, (1128, 218))
    banner.alpha_composite(w_hero, (882, 128))

    banner.convert("RGB").save(REL_DIR / "02_cover_banner_1600x900.png", optimize=True)
    print("Created 02_cover_banner_1600x900.png")

    # ------------------------------------------------------------------
    # 3. 1600x900 Feature Callout & Dual-Size Showcase Graphic
    # ------------------------------------------------------------------
    feat = make_radial_bg(1600, 900, (500, 450), (34, 38, 48), (12, 14, 18))
    fd = ImageDraw.Draw(feat)
    f_sec = cjk(32, weight=700)
    f_lbl = cjk(22, weight=600)
    f_desc = cjk(18, weight=450)
    f_small = cjk(20, weight=600)

    # Left half: Interactive Tap Zones & Live Data Callouts
    fd.text((64, 46), "四角动态数据 & 点击直达跳转", font=f_sec, fill=(244, 247, 252, 255))
    w_annot = make_watch_mockup(prev_winter, target_h=548, frame_tone="silver")
    ax0, ay0 = 198, 182
    feat.alpha_composite(w_annot, (ax0, ay0))

    wc_x = ax0 + w_annot.width // 2 - 5
    wc_y = ay0 + w_annot.height // 2
    callouts = [
        ((wc_x - 122, wc_y - 178), (48, 152), "左上 · 电量弧", "点击直达「设置」"),
        ((wc_x + 114, wc_y - 178), (646, 152), "右上 · 实时气温", "点击进「天气」· 支持零下"),
        ((wc_x - 108, wc_y + 188), (48, 732), "左下 · 三日胶囊+星期", "点击直达「日历」"),
        ((wc_x + 112, wc_y + 188), (646, 732), "右下 · 健身三环", "点击直达「今日活动」"),
    ]
    for (tx, ty), (lx_c, ly_c), title, sub in callouts:
        anchor_x = lx_c + 180 if lx_c < wc_x else lx_c - 12
        anchor_y = ly_c + 24
        fd.line([(tx, ty), (anchor_x, anchor_y)], fill=(96, 168, 255, 220), width=2)
        fd.ellipse([tx - 5, ty - 5, tx + 5, ty + 5], fill=(64, 156, 255, 255), outline=(255, 255, 255, 255), width=2)
        fd.text((lx_c, ly_c), title, font=f_lbl, fill=(242, 246, 252, 255))
        fd.text((lx_c, ly_c + 32), sub, font=f_desc, fill=(148, 160, 178, 255))

    # Top-center lock callout (dot sits neatly right above the blue lock icon)
    fd.line([(wc_x - 8, wc_y - 204), (wc_x - 8, 130)], fill=(96, 168, 255, 220), width=2)
    fd.ellipse([wc_x - 13, wc_y - 209, wc_x - 3, wc_y - 199], fill=(64, 156, 255, 255), outline=(255, 255, 255, 255), width=2)
    fd.text((wc_x - 88, 98), "顶中 · 锁屏状态蓝锁", font=f_desc, fill=(142, 204, 255, 255))

    # Vertical divider (plenty of clearance from right callout text!)
    fd.line([(892, 56), (892, 844)], fill=(52, 58, 70, 200), width=2)

    # Right half: Large vs Standard vs AOD side-by-side
    fd.text((926, 46), "双尺寸版本 & OLED 息屏效果", font=f_sec, fill=(244, 247, 252, 255))
    cards = [
        (prev_large, "silver", "撑满大盘版 (主推)", "白盘 386px · 窄边 23px"),
        (prev_std, "silver", "标准原比例版", "白盘 364px · 1:1 比例"),
        (prev_large_aod, "dark", "纯黑 OLED AOD", "低功耗息屏常显"),
    ]
    cx_start = 922
    card_gap = 18
    card_w = 202
    for idx, (im_src, tone, t1, t2) in enumerate(cards):
        mk = make_watch_mockup(im_src, target_h=298, frame_tone=tone)
        col_x = cx_start + idx * (card_w + card_gap)
        feat.alpha_composite(mk, (col_x + (card_w - mk.width) // 2, 164))
        bb1 = fd.textbbox((0, 0), t1, font=f_small)
        bb2 = fd.textbbox((0, 0), t2, font=f_desc)
        fd.text((col_x + (card_w - (bb1[2] - bb1[0])) // 2, 488), t1, font=f_small, fill=(242, 246, 252, 255))
        fd.text((col_x + (card_w - (bb2[2] - bb2[0])) // 2, 520), t2, font=f_desc, fill=(148, 158, 174, 255))

    # Bottom right summary box (alpha-composited cleanly, all bullets comfortably inside box!)
    box_overlay = Image.new("RGBA", feat.size, (0, 0, 0, 0))
    ImageDraw.Draw(box_overlay).rounded_rectangle([922, 600, 1564, 822], radius=22, fill=(24, 28, 36, 215), outline=(66, 74, 92, 195), width=2)
    feat.alpha_composite(box_overlay)
    fd = ImageDraw.Draw(feat)
    fd.text((952, 628), "双尺寸同装不冲突 · 附水平温度兼容版", font=f_lbl, fill=(240, 244, 250, 255))
    notes = [
        "• 大盘版 (ID 979850127) 与标准版 (ID 979850125) 可同时安装切换",
        "• 原生 AnalogHands_smooth[33] 实现 30fps 丝滑扫秒",
        "• 若个别固件右上角倾斜温度异常，刷入 SafeCompat 版即可",
    ]
    for i, line in enumerate(notes):
        fd.text((952, 678 + i * 38), line, font=f_desc, fill=(176, 184, 198, 255))

    feat.convert("RGB").save(REL_DIR / "03_preview_features_1600x900.png", optimize=True)
    print("Created 03_preview_features_1600x900.png")

    # ------------------------------------------------------------------
    # 4. Clean Release Binaries & Flat All-In-One ZIP (BandBBS + AstroBox)
    # ------------------------------------------------------------------
    # Primary standalone .bin (recommended for BandBBS main upload -> AstroBox 1-click install!)
    primary_bin = REL_DIR / "AppleCalifornia_RW5_Large_v1.0.bin"
    shutil.copy2(OUT_BIN_DIR / "AppleCaliforniaRW5_Large.bin", primary_bin)

    readme_txt = (
        "Redmi Watch 5 (标准版) — Apple Watch 加州圆形表盘 v1.0\n"
        "=====================================================\n"
        "适用机型：Redmi Watch 5 标准版 (432x514 / xmrw5，非 eSIM 版请自行确认)\n"
        "推荐工具：AstroBox (https://astrobox.online/) 本地安装 .bin\n\n"
        "包内 4 个版本说明（大盘版与标准版 ID 独立，可同时安装滑动对比）：\n"
        "1. AppleCalifornia_RW5_Large_v1.0.bin            [主推] 撑满大盘版 (白盘386px, ID:979850127, 倾斜温度)\n"
        "2. AppleCalifornia_RW5_Large_SafeCompat_v1.0.bin [备用] 撑满大盘兼容版 (ID:979850128, 水平温度)\n"
        "3. AppleCalifornia_RW5_Std_v1.0.bin              [可选] 苹果1:1原比例版 (白盘364px, ID:979850125, 倾斜温度)\n"
        "4. AppleCalifornia_RW5_Std_SafeCompat_v1.0.bin   [备用] 原比例兼容版 (ID:979850126, 水平温度)\n\n"
        "主要特性：\n"
        "- 30fps 顺滑扫秒 + 连续线性时/分针 + 纯黑 OLED AOD 息屏\n"
        "- 四角点击直达：左上电量->设置 / 右上温度->天气 / 左下日历->日历 / 右下三环->今日活动\n"
        "- 零下温度安全适配（支持 -19°C 等负温显示）\n"
        "- 免费学习交流分享，请勿用于商业用途。\n"
    )

    zip_path = REL_DIR / "AppleCalifornia_RW5_AllInOne_v1.0.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(OUT_BIN_DIR / "AppleCaliforniaRW5_Large.bin", "AppleCalifornia_RW5_Large_v1.0.bin")
        zf.write(OUT_BIN_DIR / "AppleCaliforniaRW5_Large_SafeCompat.bin", "AppleCalifornia_RW5_Large_SafeCompat_v1.0.bin")
        zf.write(OUT_BIN_DIR / "AppleCaliforniaRW5.bin", "AppleCalifornia_RW5_Std_v1.0.bin")
        zf.write(OUT_BIN_DIR / "AppleCaliforniaRW5_SafeCompat.bin", "AppleCalifornia_RW5_Std_SafeCompat_v1.0.bin")
        zf.writestr("安装说明.txt", readme_txt.encode("utf-8"))

    print(f"Created {primary_bin.name} ({primary_bin.stat().st_size:,} bytes)")
    print(f"Created {zip_path.name} ({zip_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_release_kit()
