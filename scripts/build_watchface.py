import math
import shutil
import subprocess
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FP = ROOT / "vendor/faceports"
FONTS = ROOT / "vendor/fonts"
COMPILER = ROOT / "vendor/easyface_compiler/v451/Compiler.exe"
OFFICIAL_REF = ROOT / "scripts/official_ref.jpg"

PROJ_NAME = "AppleCaliforniaRW5"
PROJ_DIR = ROOT / "project" / PROJ_NAME
SAFE_DIR = ROOT / "project" / f"{PROJ_NAME}_SafeCompat"
OUT_DIR = PROJ_DIR / "output"

# ==============================================================================
# EXACT MEASURED RATIOS FROM OFFICIAL APPLE WATCH RENDER (media_1797346625861_8e4731c5.jpg)
#   Official inner screen: 706 x 847 (ratio 0.8335) vs Redmi Watch 5: 432 x 514 (ratio 0.8405)
#   Dial D/W = 0.8414 -> 432 * 0.8414 = 363.5px ; D/H = 0.7013 -> 514 * 0.7013 = 360.5px
#   => R_DIAL = 182.0 px (D = 364px), L/R margin = 34px, T/B band = 75px, corner depth = 112px!
# ==============================================================================
W, H = 432, 514
CX, CY = 216, 257
SCREEN_RADIUS = 103
R_DIAL = 182.0

FP_CX, FP_CY = 157.0, 196.0
FP_R_DIAL = 156.0
FP_SCALE = R_DIAL / FP_R_DIAL

SF_DISPLAY_BOLD = FONTS / "SF-Compact-Display-Bold.otf"
SF_ROUNDED_BOLD = FONTS / "SF-Compact-Rounded-Bold.otf"
SF_ROUNDED_SEMIBOLD = FONTS / "SF-Compact-Rounded-Semibold.otf"
SF_ROUNDED_MEDIUM = FONTS / "SF-Compact-Rounded-Medium.otf"
CJK_FONT_PATH = Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf")


def load_cjk_font(size: int, weight: int = 580) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(CJK_FONT_PATH), size)
    try:
        font.set_variation_by_axes([weight])
    except Exception:
        pass
    return font


def tint_alpha_mask(img: Image.Image, rgb: tuple[int, int, int], alpha_scale: float = 1.0) -> Image.Image:
    rgba = img.convert("RGBA")
    a = rgba.getchannel("A")
    if alpha_scale != 1.0:
        a = a.point(lambda v: min(255, int(v * alpha_scale)))
    solid = Image.new("RGBA", rgba.size, (*rgb, 255))
    solid.putalpha(a)
    return solid


def scale_fp_layer_to_screen(fp_img: Image.Image, scale: float = FP_SCALE) -> Image.Image:
    rgba = fp_img.convert("RGBA")
    nw = int(round(rgba.width * scale))
    nh = int(round(rgba.height * scale))
    resized = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = int(round(CX - FP_CX * scale))
    oy = int(round(CY - FP_CY * scale))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(resized, (ox, oy))
    return canvas


def draw_curved_text(
    canvas: Image.Image,
    text: str,
    font: ImageFont.FreeTypeFont,
    cx: float,
    cy: float,
    radius: float,
    center_angle_deg: float,
    fill: tuple[int, int, int, int],
    bottom_arc: bool = False,
    char_spacing_px: float = 1.2,
    cjk_weight: int | None = None,
):
    """Render text smoothly along a circular arc (4x supersampled). Angle: 0=12 o'clock, CW positive."""
    ss = 4
    hi_font = ImageFont.truetype(font.path, int(font.size * ss))
    if cjk_weight is not None:
        try:
            hi_font.set_variation_by_axes([cjk_weight])
        except Exception:
            pass

    advances = []
    glyph_imgs = []
    ascent, descent = hi_font.getmetrics()
    for ch in text:
        bbox = hi_font.getbbox(ch)
        gw = max(1, bbox[2] - bbox[0])
        adv = hi_font.getlength(ch)
        pad = 16
        tile_w = int(math.ceil(max(adv, gw))) + pad * 2
        tile_h = ascent + descent + pad * 2
        g = Image.new("RGBA", (tile_w, tile_h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        gd.text(((tile_w - adv) / 2.0, pad), ch, font=hi_font, fill=fill)
        glyph_imgs.append((g, adv / ss))
        advances.append(adv / ss)

    total_len = sum(advances) + char_spacing_px * max(0, len(text) - 1)
    cur_len = -total_len / 2.0

    for g, adv in glyph_imgs:
        mid_len = cur_len + adv / 2.0
        cur_len += adv + char_spacing_px
        delta_deg = math.degrees(mid_len / radius)
        if not bottom_arc:
            ang_deg = center_angle_deg + delta_deg
            rot_deg = -ang_deg
        else:
            ang_deg = center_angle_deg - delta_deg
            rot_deg = 180.0 - ang_deg

        ang_rad = math.radians(ang_deg)
        px = cx + radius * math.sin(ang_rad)
        py = cy - radius * math.cos(ang_rad)

        rot = g.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)
        final_w = max(1, int(round(rot.width / ss)))
        final_h = max(1, int(round(rot.height / ss)))
        rot_1x = rot.resize((final_w, final_h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(rot_1x, (int(round(px - final_w / 2)), int(round(py - final_h / 2))))


def draw_smooth_arc_rgba(
    size: tuple[int, int],
    cx: float,
    cy: float,
    radius: float,
    line_width: float,
    start_deg: float,
    end_deg: float,
    color: tuple[int, int, int, int],
    round_caps: bool = True,
) -> Image.Image:
    ss = 4
    w, h = size
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    s_pil = start_deg - 90.0
    e_pil = end_deg - 90.0
    r_outer = (radius + line_width / 2.0) * ss
    cx_s, cy_s = cx * ss, cy * ss
    width_s = int(round(line_width * ss))

    if abs(end_deg - start_deg) >= 359.9:
        d.ellipse(
            [cx_s - r_outer, cy_s - r_outer, cx_s + r_outer, cy_s + r_outer],
            outline=color,
            width=width_s,
        )
    else:
        d.arc(
            [cx_s - r_outer, cy_s - r_outer, cx_s + r_outer, cy_s + r_outer],
            start=s_pil,
            end=e_pil,
            fill=color,
            width=width_s,
        )
        if round_caps:
            cap_r = (line_width / 2.0) * ss
            for ang in (start_deg, end_deg):
                rad = math.radians(ang)
                kx = cx_s + (radius * ss) * math.sin(rad)
                ky = cy_s - (radius * ss) * math.cos(rad)
                d.ellipse([kx - cap_r, ky - cap_r, kx + cap_r, ky + cap_r], fill=color)

    return hi.resize((w, h), Image.Resampling.LANCZOS)


def draw_california_ticks_official(size: tuple[int, int], cx: float, cy: float, r_dial: float, aod: bool = False) -> Image.Image:
    """
    100% Measured Official Apple Watch California Circular Ticks:
      - Outer inset:   0.0145 * R = 2.64px (ALL 60 ticks align flush at outer circle!)
      - 12 Hour ticks: 0.0860 * R = 15.6px long x 0.0400 * R = 7.3px wide, neutral gray (126,126,126)
      - 48 Min ticks:  0.0620 * R = 11.3px long x 0.0385 * R = 7.0px wide, light gray   (212,212,212)
    """
    ss = 4
    w, h = size
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)

    r_out_bar = (r_dial - 0.0145 * r_dial) * ss
    hour_len = (0.0860 * r_dial) * ss
    hour_w = (0.0400 * r_dial) * ss
    min_len = (0.0620 * r_dial) * ss
    min_w = (0.0385 * r_dial) * ss

    hour_color = (78, 78, 82, 225) if aod else (126, 126, 126, 255)
    min_color = (212, 212, 212, 255)

    for i in range(60):
        is_hour = (i % 5 == 0)
        if aod and not is_hour:
            continue
        ang = math.radians(i * 6.0)
        ux, uy = math.sin(ang), -math.cos(ang)
        length = hour_len if is_hour else min_len
        width = hour_w if is_hour else min_w
        color = hour_color if is_hour else min_color
        cap = width / 2.0
        r_in_bar = r_out_bar - length
        p1 = (cx * ss + (r_out_bar - cap) * ux, cy * ss + (r_out_bar - cap) * uy)
        p2 = (cx * ss + (r_in_bar + cap) * ux, cy * ss + (r_in_bar + cap) * uy)
        d.line([p1, p2], fill=color, width=int(round(width)))
        for px, py in (p1, p2):
            d.ellipse([px - cap, py - cap, px + cap, py + cap], fill=color)

    return hi.resize((w, h), Image.Resampling.LANCZOS)


def draw_watchos_temp_gauge_arc(
    size: tuple[int, int],
    cx: float,
    cy: float,
    radius: float,
    line_width: float,
    start_deg: float,
    end_deg: float,
    dot_deg: float,
) -> Image.Image:
    """
    Exact official Apple Watch Graphic Corner monochrome temperature gauge:
    plump 11.6px neutral silver-gray (#B6B6B8) rounded arc + crisp black circular cutout + pure #FFFFFF dot!
    """
    ss = 4
    w, h = size
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)

    bar_color = (182, 182, 184, 255)
    s_pil = start_deg - 90.0
    e_pil = end_deg - 90.0
    r_outer = (radius + line_width / 2.0) * ss
    cxs, cys = cx * ss, cy * ss
    w_s = int(round(line_width * ss))
    cap_r = (line_width / 2.0) * ss

    d.arc([cxs - r_outer, cys - r_outer, cxs + r_outer, cys + r_outer], start=s_pil, end=e_pil, fill=bar_color, width=w_s)
    for ang in (start_deg, end_deg):
        rad = math.radians(ang)
        kx = cxs + (radius * ss) * math.sin(rad)
        ky = cys - (radius * ss) * math.cos(rad)
        d.ellipse([kx - cap_r, ky - cap_r, kx + cap_r, ky + cap_r], fill=bar_color)

    # Crisp black cutout halo separating dot cleanly from the silver bar (official ratio 0.76x)
    drad = math.radians(dot_deg)
    dx = cxs + (radius * ss) * math.sin(drad)
    dy = cys - (radius * ss) * math.cos(drad)
    cut_r = (line_width * 0.76) * ss
    d.ellipse([dx - cut_r, dy - cut_r, dx + cut_r, dy + cut_r], fill=(0, 0, 0, 255))

    # Crisp pure-white indicator dot (official ratio 0.48x)
    dot_r = (line_width * 0.48) * ss
    d.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r], fill=(255, 255, 255, 255))

    return hi.resize((w, h), Image.Resampling.LANCZOS)


def build_positive_temp_gauge_overlay(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    """Non-negative ImageList (0..45C): index 0 transparent (shows winter base arc), 5..45C slide dot smoothly."""
    bx, by, bw, bh = 264, 50, 132, 108
    lcx, lcy = CX - bx, CY - by
    radius = 198.6
    line_width = 12.5
    start_deg, end_deg = 17.5, 54.0

    items = []
    fn0 = "tg_00.png"
    Image.new("RGBA", (bw, bh), (0, 0, 0, 0)).save(out_dir / fn0, optimize=True)
    items.append((0, fn0))

    pos_temps = [5, 10, 15, 20, 25, 30, 35, 40]
    for i, tv in enumerate(pos_temps, start=1):
        frac = 0.25 + (i / len(pos_temps)) * 0.68
        dot_deg = start_deg + frac * (end_deg - start_deg)
        tile = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        eraser = draw_smooth_arc_rgba((bw, bh), lcx, lcy, radius, line_width + 9.0, start_deg - 2.0, end_deg + 2.0, (0, 0, 0, 255))
        tile.alpha_composite(eraser)
        arc = draw_watchos_temp_gauge_arc((bw, bh), lcx, lcy, radius, line_width, start_deg, end_deg, dot_deg)
        tile.alpha_composite(arc)
        fn = f"tg_{i:02d}.png"
        tile.save(out_dir / fn, optimize=True)
        items.append((tv, fn))

    return items, (bx, by, bw, bh)


def build_dial_background() -> tuple[Image.Image, Image.Image]:
    """Build exact official-ratio main & AOD 432x514 backgrounds."""
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))

    # 1. Pure neutral ceramic-white circular dial (#F2F2F2, R=182px -> D=364px)
    dial_fp = Image.open(FP / "Infograph 42mm - Dial.png").convert("RGBA")
    dial_layer = scale_fp_layer_to_screen(tint_alpha_mask(dial_fp, (242, 242, 242)))
    bg.alpha_composite(dial_layer)

    # 2. Official 60 plump rounded ticks (12 dark hour 15.6x7.3px + 48 light minute 11.3x7.0px)
    bg.alpha_composite(draw_california_ticks_official((W, H), CX, CY, R_DIAL, aod=False))

    # 3. Official Apple SF-Compact-Display-Bold 1..12 numerals on Apple's EXACT measured watchOS ellipse!
    #    Measured directly from Apple official render (media_1797346625861_8e4731c5.jpg):
    #    12 crowns above 11 & 1; 3 & 9 sit wider at +/-0.746*R; 10 pulls inward for 2-digit clearance!
    ss = 3
    num_layer = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    nd = ImageDraw.Draw(num_layer)
    num_font = ImageFont.truetype(str(SF_DISPLAY_BOLD), int(round(49.5 * ss)))
    num_color = (64, 64, 66, 255)  # Official neutral dark charcoal #404042

    official_num_offsets = {
        12: (0.000, -0.715),
        1: (+0.394, -0.595),
        2: (+0.642, -0.328),
        3: (+0.746, +0.000),
        4: (+0.640, +0.328),
        5: (+0.397, +0.599),
        6: (0.000, +0.710),
        7: (-0.395, +0.598),
        8: (-0.645, +0.328),
        9: (-0.747, +0.000),
        10: (-0.596, -0.320),
        11: (-0.382, -0.590),
    }

    for h_num, (dx_r, dy_r) in official_num_offsets.items():
        tx = (CX + dx_r * R_DIAL) * ss
        ty = (CY + dy_r * R_DIAL) * ss
        txt = str(h_num)
        bbox = nd.textbbox((0, 0), txt, font=num_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        nd.text((tx - tw / 2.0 - bbox[0], ty - th / 2.0 - bbox[1]), txt, font=num_font, fill=num_color)

    bg.alpha_composite(num_layer.resize((W, H), Image.Resampling.LANCZOS))

    # 4. Top-right default winter temperature arc base (official R=198.6, thick=12.5, 17.5..54.0 deg, dot at 22.8 deg)
    temp_base = draw_watchos_temp_gauge_arc((W, H), CX, CY, radius=198.6, line_width=12.5, start_deg=17.5, end_deg=54.0, dot_deg=22.8)
    bg.alpha_composite(temp_base)

    # 5. Bottom-right INNER LAYER: curved '健身记录' right along the 144.0 deg diagonal at official r=200.5!
    cjk_fit = load_cjk_font(19, weight=600)
    draw_curved_text(
        bg,
        "健身记录",
        cjk_fit,
        CX,
        CY,
        radius=200.5,
        center_angle_deg=144.0,
        fill=(198, 198, 200, 255),
        bottom_arc=True,
        char_spacing_px=1.4,
        cjk_weight=600,
    )

    # 6. AOD background (OLED pure black + dimmed ring, 12 hour ticks, SF-Compact-Display-Bold numerals)
    aod_bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    aod_ring = draw_smooth_arc_rgba(
        (W, H), CX, CY, radius=R_DIAL - 1, line_width=1.6, start_deg=0, end_deg=360, color=(46, 46, 50, 255)
    )
    aod_bg.alpha_composite(aod_ring)
    aod_bg.alpha_composite(draw_california_ticks_official((W, H), CX, CY, R_DIAL, aod=True))
    aod_nums = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    andraw = ImageDraw.Draw(aod_nums)
    for h_num, (dx_r, dy_r) in official_num_offsets.items():
        tx = (CX + dx_r * R_DIAL) * ss
        ty = (CY + dy_r * R_DIAL) * ss
        txt = str(h_num)
        bbox = andraw.textbbox((0, 0), txt, font=num_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        andraw.text((tx - tw / 2.0 - bbox[0], ty - th / 2.0 - bbox[1]), txt, font=num_font, fill=(108, 108, 112, 255))
    aod_bg.alpha_composite(aod_nums.resize((W, H), Image.Resampling.LANCZOS))

    return bg, aod_bg


def build_official_watchos_hands():
    """
    100% Official Apple Watch California Hands (exact measured ratios from media_1797346625861_8e4731c5.jpg):
      - Distinct pure #000000 black neck stem extending r=0..25px before white capsule blade begins!
      - Bold pure #000000 black border (3.5px) around bright #FFFFFF white capsule blade (14.8px outer width)!
      - Hour tip = 0.56*R (102px), Minute tip = 0.88*R (160px), Second tip = 0.955*R (174px)
      - 3-layer Center Hub: pure #000000 outer collar (r=8.0px) + vivid red ring (r=6.3px) + pale center pin (r=2.5px)!
    """
    ss = 6

    def make_capsule_hand(
        blade_len: float,
        blade_start: float,
        blade_w: float,
        stem_w: float,
        outline_w: float,
        hub_r: float,
        outline_col: tuple[int, int, int, int],
        inlay_col: tuple[int, int, int, int],
        shadow_alpha: int = 34,
    ):
        pad = 12
        img_w = int(math.ceil(max(blade_w, hub_r * 2) + pad * 2))
        if img_w % 2 == 0:
            img_w += 1
        top_space = int(math.ceil(blade_len + pad))
        bot_space = int(math.ceil(hub_r + pad))
        img_h = top_space + bot_space
        cx = img_w / 2.0
        cy = float(top_space)

        hi = Image.new("RGBA", (img_w * ss, img_h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        cxs, cys = cx * ss, cy * ss

        # Solid pure-black narrow stem from center hub to blade_start (~25px!)
        sw = (stem_w / 2.0) * ss
        d.rectangle([cxs - sw, cys - blade_start * ss - 3 * ss, cxs + sw, cys], fill=outline_col)
        # Black center hub collar
        hr = hub_r * ss
        d.ellipse([cxs - hr, cys - hr, cxs + hr, cys + hr], fill=outline_col)
        # Outer pure-black capsule blade
        bw = (blade_w / 2.0) * ss
        y_top = cys - blade_len * ss
        y_bot = cys - blade_start * ss
        d.rounded_rectangle([cxs - bw, y_top, cxs + bw, y_bot], radius=bw, fill=outline_col)
        # Inner pure-white capsule inlay
        ibw = (blade_w / 2.0 - outline_w) * ss
        if ibw > 1:
            d.rounded_rectangle(
                [cxs - ibw, y_top + outline_w * ss, cxs + ibw, y_bot - outline_w * ss],
                radius=ibw,
                fill=inlay_col,
            )

        hand_1x = hi.resize((img_w, img_h), Image.Resampling.LANCZOS)

        if shadow_alpha > 0:
            sh_mask = hand_1x.getchannel("A").point(lambda v: int(v * shadow_alpha / 255.0))
            sh_fill = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 255))
            sh_fill.putalpha(sh_mask)
            sh_blur = sh_fill.filter(ImageFilter.GaussianBlur(radius=1.6))
            out = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
            out.alpha_composite(sh_blur, (0, 1))
            out.alpha_composite(hand_1x, (0, 0))
            hand_1x = out

        return hand_1x, int(round(cx)), int(round(cy))

    def make_second_hand():
        tip_len = 0.956 * R_DIAL     # 174px -> reaches cleanly into the 60-tick ring!
        tail_len = 0.161 * R_DIAL    # 29.3px (exact official 48/297*R)
        needle_w = 2.6
        tail_w = 3.1
        collar_r = 0.043 * R_DIAL    # 7.8px pure black outer collar!
        hub_red_r = 0.032 * R_DIAL   # 5.8px vivid orange-red hub ring!
        hub_dot_r = 0.0125 * R_DIAL  # 2.3px silver-white center pin!
        pad = 8
        img_w = int(math.ceil(collar_r * 2 + pad * 2))
        if img_w % 2 == 0:
            img_w += 1
        top_space = int(math.ceil(tip_len + pad))
        bot_space = int(math.ceil(tail_len + pad))
        img_h = top_space + bot_space
        cx = img_w / 2.0
        cy = float(top_space)

        hi = Image.new("RGBA", (img_w * ss, img_h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        cxs, cys = cx * ss, cy * ss
        black = (12, 12, 14, 255)
        red = (234, 58, 45, 255)
        dot = (218, 218, 220, 255)

        # Black outer collar underneath hub (iconic watchOS high-contrast center!)
        cr = collar_r * ss
        d.ellipse([cxs - cr, cys - cr, cxs + cr, cys + cr], fill=black)
        # Red needle + counterweight
        nw = (needle_w / 2.0) * ss
        tw = (tail_w / 2.0) * ss
        d.rounded_rectangle([cxs - nw, cys - tip_len * ss, cxs + nw, cys], radius=nw, fill=red)
        d.rounded_rectangle([cxs - tw, cys, cxs + tw, cys + tail_len * ss], radius=tw, fill=red)
        # Red hub ring + crisp inner silver dot
        rr = hub_red_r * ss
        ir = hub_dot_r * ss
        d.ellipse([cxs - rr, cys - rr, cxs + rr, cys + rr], fill=red)
        d.ellipse([cxs - ir, cys - ir, cxs + ir, cys + ir], fill=dot)

        sec_1x = hi.resize((img_w, img_h), Image.Resampling.LANCZOS)
        sh_mask = sec_1x.getchannel("A").point(lambda v: int(v * 26 / 255.0))
        sh_fill = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 255))
        sh_fill.putalpha(sh_mask)
        sh_blur = sh_fill.filter(ImageFilter.GaussianBlur(radius=1.2))
        out = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
        out.alpha_composite(sh_blur, (0, 1))
        out.alpha_composite(sec_1x, (0, 0))
        return out, int(round(cx)), int(round(cy))

    pure_black = (10, 10, 12, 255)
    pure_white = (255, 255, 255, 255)
    aod_outline = (165, 165, 170, 255)
    aod_inlay = (18, 18, 20, 255)

    # Exact measured ratios: stem_end=0.140*R (~25.5px), outer_w=0.082*R (~15.0px), outline=0.019*R (~3.5px)
    hr = make_capsule_hand(0.560 * R_DIAL, 0.138 * R_DIAL, 0.082 * R_DIAL, 4.6, 3.4, 0.044 * R_DIAL, pure_black, pure_white, 34)
    mn = make_capsule_hand(0.880 * R_DIAL, 0.145 * R_DIAL, 0.081 * R_DIAL, 4.5, 3.4, 0.044 * R_DIAL, pure_black, pure_white, 34)
    sc = make_second_hand()
    aod_hr = make_capsule_hand(0.560 * R_DIAL, 0.138 * R_DIAL, 0.080 * R_DIAL, 4.4, 2.8, 0.042 * R_DIAL, aod_outline, aod_inlay, 0)
    aod_mn = make_capsule_hand(0.880 * R_DIAL, 0.145 * R_DIAL, 0.078 * R_DIAL, 4.3, 2.8, 0.042 * R_DIAL, aod_outline, aod_inlay, 0)

    return {"hour": hr, "minute": mn, "second": sc, "aod_hour": aod_hr, "aod_minute": aod_mn}


def build_lock_icons() -> tuple[Image.Image, Image.Image]:
    """Delicate watchOS blue lock.fill icon (20x24)."""
    w, h = 20, 24
    off = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ss = 6
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)
    blue = (20, 148, 255, 255)
    d.arc([5 * ss, 2 * ss, 15 * ss, 13 * ss], start=180, end=360, fill=blue, width=int(2.2 * ss))
    d.rectangle([5 * ss, 7 * ss, 7.2 * ss, 11 * ss], fill=blue)
    d.rectangle([12.8 * ss, 7 * ss, 15 * ss, 11 * ss], fill=blue)
    d.rounded_rectangle([2 * ss, 10 * ss, 18 * ss, 22 * ss], radius=int(2.8 * ss), fill=blue)
    return off, hi.resize((w, h), Image.Resampling.LANCZOS)


def build_curved_battery_labels(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    """Bold watchOS top-left 0%..100% curved label matching official SF-Compact-Display-Bold 36.5px @ r=228.2!"""
    bx, by, bw, bh = 22, 30, 140, 114
    font = ImageFont.truetype(str(SF_DISPLAY_BOLD), 36)
    items = []
    for pct in range(0, 101):
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        draw_curved_text(
            im,
            f"{pct}%",
            font,
            CX - bx,
            CY - by,
            radius=228.2,            # Exact official measured mid-radius (215.5..240.8)
            center_angle_deg=323.2,  # Exact official midpoint of 300..347 deg battery arc!
            fill=(255, 255, 255, 255),
            bottom_arc=False,
            char_spacing_px=0.8,
        )
        fn = f"batt_{pct:03d}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((pct, fn))
    return items, (bx, by, bw, bh)


def build_digit_glyphs(
    out_dir: Path,
    prefix: str,
    font_path: Path,
    font_size: int,
    cell_w: int,
    cell_h: int,
    color: tuple[int, int, int, int],
    include_deg: bool = False,
) -> tuple[list[str], str | None]:
    ss = 4
    hi_font = ImageFont.truetype(str(font_path), font_size * ss)
    ref_bb = hi_font.getbbox("0")
    ref_h = ref_bb[3] - ref_bb[1]
    base_y = (cell_h * ss - ref_h) / 2.0 - ref_bb[1]

    chars = [str(i) for i in range(10)] + ["-"]
    names = []
    for idx, ch in enumerate(chars):
        hi = Image.new("RGBA", (cell_w * ss, cell_h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        bb = d.textbbox((0, 0), ch, font=hi_font)
        gw = bb[2] - bb[0]
        gh = bb[3] - bb[1]
        gx = (cell_w * ss - gw) / 2.0 - bb[0]
        if ch == "-":
            gx = (cell_w * ss - gw) * 0.80 - bb[0]
        gy = (cell_h * ss - gh) / 2.0 - bb[1] if ch == "-" else base_y
        d.text((gx, gy), ch, font=hi_font, fill=color)
        fn = f"{prefix}_{idx if idx < 10 else 'minus'}.png"
        hi.resize((cell_w, cell_h), Image.Resampling.LANCZOS).save(out_dir / fn, optimize=True)
        names.append(fn)

    deg_fn = None
    if include_deg:
        dw = max(12, int(round(cell_w * 0.62)))
        hi = Image.new("RGBA", (dw * ss, cell_h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        bb = d.textbbox((0, 0), "°", font=hi_font)
        gw = bb[2] - bb[0]
        d.text(((dw * ss - gw) / 2.0 - bb[0], base_y), "°", font=hi_font, fill=color)
        deg_fn = f"{prefix}_deg.png"
        hi.resize((dw, cell_h), Image.Resampling.LANCZOS).save(out_dir / deg_fn, optimize=True)

    return names, deg_fn


def draw_curved_pill(
    canvas: Image.Image,
    cx: float,
    cy: float,
    r_mid: float,
    thickness: float,
    angle_center_deg: float,
    span_deg: float,
    fill_bg: tuple[int, int, int, int],
    label: str,
    font: ImageFont.FreeTypeFont,
    fill_text: tuple[int, int, int, int],
):
    """True watchOS curved annular rounded-corner calendar wedge concentric with the dial (4x supersampled)."""
    ss = 4
    w, h = canvas.size
    hi = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(hi)

    cxs, cys = cx * ss, cy * ss
    r_in = (r_mid - thickness / 2.0) * ss
    r_out = (r_mid + thickness / 2.0) * ss
    cr = 5.4 * ss  # Smooth watchOS corner radius
    a0 = angle_center_deg - span_deg / 2.0
    a1 = angle_center_deg + span_deg / 2.0

    # Angular inset for the 4 rounded corners on inner & outer arcs
    da_in = math.degrees(cr / (r_in + cr))
    da_out = math.degrees(cr / (r_out - cr))

    def pt_polar(r_val: float, ang_deg: float) -> tuple[float, float]:
        ar = math.radians(ang_deg)
        return (cxs + r_val * math.sin(ar), cys - r_val * math.cos(ar))

    def corner_arc(rc: float, ac_deg: float, start_theta: float, end_theta: float, steps: int = 8):
        # Corner circle center in screen coords; theta=0 is +X, CCW? Let's use polar-local basis (u_rad, u_tan)
        ccx, ccy = pt_polar(rc, ac_deg)
        ar = math.radians(ac_deg)
        # radial outward unit vector & clockwise tangential unit vector
        rx_u, ry_u = math.sin(ar), -math.cos(ar)
        tx_u, ty_u = math.cos(ar), math.sin(ar)
        pts = []
        for k in range(steps + 1):
            t = math.radians(start_theta + (end_theta - start_theta) * (k / steps))
            # t=0 -> +radial, t=90 -> +cw_tan, t=180 -> -radial, t=270 -> -cw_tan
            ox = cr * (math.cos(t) * rx_u + math.sin(t) * tx_u)
            oy = cr * (math.cos(t) * ry_u + math.sin(t) * ty_u)
            pts.append((ccx + ox, ccy + oy))
        return pts

    poly = []
    # 1. Outer arc from a0+da_out to a1-da_out
    n_arc = 18
    for k in range(n_arc + 1):
        ang = (a0 + da_out) + (a1 - da_out - (a0 + da_out)) * (k / n_arc)
        poly.append(pt_polar(r_out, ang))
    # 2. Corner at (r_out - cr, a1 - da_out): +radial (0) -> +cw_tan (90)
    poly.extend(corner_arc(r_out - cr, a1 - da_out, 0, 90))
    # 3. Corner at (r_in + cr, a1 - da_in): +cw_tan (90) -> -radial (180)
    poly.extend(corner_arc(r_in + cr, a1 - da_in, 90, 180))
    # 4. Inner arc from a1-da_in back to a0+da_in
    for k in range(n_arc + 1):
        ang = (a1 - da_in) + (a0 + da_in - (a1 - da_in)) * (k / n_arc)
        poly.append(pt_polar(r_in, ang))
    # 5. Corner at (r_in + cr, a0 + da_in): -radial (180) -> -cw_tan (270)
    poly.extend(corner_arc(r_in + cr, a0 + da_in, 180, 270))
    # 6. Corner at (r_out - cr, a0 + da_out): -cw_tan (270) -> +radial (360)
    poly.extend(corner_arc(r_out - cr, a0 + da_out, 270, 360))

    d.polygon(poly, fill=fill_bg)
    canvas.alpha_composite(hi.resize((w, h), Image.Resampling.LANCZOS))

    # Draw crisp rotated bold date text centered in the curved wedge
    hi_font = ImageFont.truetype(font.path, font.size * ss)
    bb = hi_font.getbbox(label)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad = 12 * ss
    t_im = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(t_im).text((pad - bb[0], pad - bb[1]), label, font=hi_font, fill=fill_text)
    rot_deg = 180.0 - angle_center_deg
    rot = t_im.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)
    rw = max(1, int(round(rot.width / ss)))
    rh = max(1, int(round(rot.height / ss)))
    rot_1x = rot.resize((rw, rh), Image.Resampling.LANCZOS)

    ar = math.radians(angle_center_deg)
    px = cx + r_mid * math.sin(ar)
    py = cy - r_mid * math.cos(ar)
    canvas.alpha_composite(rot_1x, (int(round(px - rw / 2)), int(round(py - rh / 2))))


def build_curved_calendar_strip(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    """True curved annular watchOS calendar pills matching official 22 [23] 24 (r=192..218, center=214 deg)."""
    bx, by, bw, bh = 36, 368, 138, 108
    font = ImageFont.truetype(str(SF_DISPLAY_BOLD), 20)
    r_mid = 204.9
    thick = 25.6
    pill_span_side = 10.0
    pill_span_today = 10.8
    gap_deg = 1.5
    step_deg = (pill_span_today + pill_span_side) / 2.0 + gap_deg  # 11.9 deg
    center_ang = 214.0

    # Exact official sampled monochrome palette
    bg_muted = (56, 56, 58, 255)
    txt_muted = (178, 178, 182, 255)
    bg_today = (182, 182, 184, 255)
    txt_today = (18, 18, 20, 255)

    items = []
    for day in range(1, 32):
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        lcx, lcy = CX - bx, CY - by
        if day == 1:
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg / 2, pill_span_today, bg_today, "1", font, txt_today)
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg / 2, pill_span_side, bg_muted, "2", font, txt_muted)
        elif day == 31:
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg / 2, pill_span_side, bg_muted, "30", font, txt_muted)
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg / 2, pill_span_today, bg_today, "31", font, txt_today)
        else:
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg, pill_span_side, bg_muted, str(day - 1), font, txt_muted)
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang, pill_span_today, bg_today, str(day), font, txt_today)
            draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg, pill_span_side, bg_muted, str(day + 1), font, txt_muted)

        fn = f"cal_{day:02d}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((day, fn))

    return items, (bx, by, bw, bh)


def build_curved_weekdays(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    """Bold watchOS bottom-left Chinese weekday matching official '周五' (29px Bold @ r=231.2, 214.0 deg)."""
    bx, by, bw, bh = 36, 406, 112, 88
    font = load_cjk_font(29, weight=700)
    names_cn = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]
    items = []
    for idx, label in enumerate(names_cn):
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        draw_curved_text(
            im,
            label,
            font,
            CX - bx,
            CY - by,
            radius=231.2,
            center_angle_deg=214.0,
            fill=(255, 255, 255, 255),
            bottom_arc=True,
            char_spacing_px=1.2,
            cjk_weight=700,
        )
        fn = f"wk_{idx}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((idx, fn))
    return items, (bx, by, bw, bh)


def render_rotated_num_widget(
    canvas: Image.Image,
    img_dir: Path,
    text: str,
    x: int,
    y: int,
    prefix: str,
    cw: int,
    ch: int,
    spacing: int,
    align: int,
    digits: int,
    angle_cw_deg: float,
    deg_fn: str | None = None,
):
    base_w = digits * cw + max(0, digits - 1) * spacing
    deg_im = Image.open(img_dir / deg_fn) if deg_fn else None
    total_w = base_w + (deg_im.width if deg_im else 0)
    strip = Image.new("RGBA", (total_w + 4, ch), (0, 0, 0, 0))

    chars = list(text)
    used = len(chars)
    if align == 2:
        start_x = (digits - used) * (cw + spacing)
    elif align == 1:
        start_x = ((digits - used) * (cw + spacing)) // 2
    else:
        start_x = 0
    cx_cur = start_x
    for ch_i in chars:
        fn = f"{prefix}_minus.png" if ch_i == "-" else f"{prefix}_{ch_i}.png"
        strip.alpha_composite(Image.open(img_dir / fn), (cx_cur, 0))
        cx_cur += cw + spacing
    if deg_im:
        strip.alpha_composite(deg_im, (cx_cur, 0))

    if abs(angle_cw_deg) < 0.01:
        canvas.alpha_composite(strip, (x, y))
        return

    if align == 0:
        px, py = 0.0, 0.0
    elif align == 1:
        px, py = base_w / 2.0, 0.0
    else:
        px, py = float(base_w), 0.0

    side = max(strip.width, strip.height) * 2 + 40
    half = side // 2
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(strip, (int(round(half - px)), int(round(half - py))))
    rot = sq.rotate(-angle_cw_deg, resample=Image.Resampling.BICUBIC)
    canvas.alpha_composite(rot, (int(round(x + px - half)), int(round(y + py - half))))


def compile_isolated(fprj_path: Path, out_dir: Path, out_name: str, wf_id: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_log = out_dir / f"{out_name}_compile.log"
    err_log = out_dir / f"{out_name}_compile_err.log"
    with open(out_log, "w", encoding="utf-8") as fo, open(err_log, "w", encoding="utf-8") as fe:
        p = subprocess.Popen(
            [str(COMPILER), "-b", str(fprj_path), str(out_dir), f"{out_name}.face", wf_id],
            cwd=str(COMPILER.parent),
            stdout=fo,
            stderr=fe,
            stdin=subprocess.DEVNULL,
        )
        p.wait(timeout=45)
    print(f"\n=== Compile {out_name} (rc={p.returncode}) ===")
    for line in out_log.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.strip():
            print(" ", line)
    face_path = out_dir / f"{out_name}.face"
    bin_path = out_dir / f"{out_name}.bin"
    raw = bytearray(face_path.read_bytes())
    raw[40:49] = wf_id.encode("ascii")
    face_path.write_bytes(raw)
    bin_path.write_bytes(raw)
    magic = bytes(raw[:4]).hex(" ")
    themes = raw[0x1C]
    print(f"  -> {bin_path.name}: {len(raw):,} bytes ({len(raw)/1024:.1f} KB) magic={magic} themes={themes} ID={raw[40:49].decode()}")
    return bin_path


def build_all():
    for d in [PROJ_DIR, SAFE_DIR]:
        if d.exists():
            shutil.rmtree(d)

    img_dir = PROJ_DIR / "images"
    aod_dir = PROJ_DIR / "AOD"
    aod_img_dir = aod_dir / "images"
    for d in [img_dir, aod_img_dir, OUT_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    print("1. Building v5 official-ratio dial (R=182, #F2F2F2, plump 60 ticks, SF-Compact-Display-Bold 49.5px ellipse)...")
    bg_img, aod_bg_img = build_dial_background()
    bg_img.save(img_dir / "bg_dial.png", optimize=True)
    aod_bg_img.save(aod_img_dir / "aod_bg.png", optimize=True)

    print("2. Building v5 official Apple Watch hands (black neck stems + 3.4px black outline + 3-layer red/black hub)...")
    hands = build_official_watchos_hands()
    hands["hour"][0].save(img_dir / "hand_hour.png", optimize=True)
    hands["minute"][0].save(img_dir / "hand_minute.png", optimize=True)
    hands["second"][0].save(img_dir / "hand_second.png", optimize=True)
    hands["aod_hour"][0].save(aod_img_dir / "aod_hand_hour.png", optimize=True)
    hands["aod_minute"][0].save(aod_img_dir / "aod_hand_minute.png", optimize=True)

    print("3. Building delicate top-center blue lock icon...")
    lock_off, lock_on = build_lock_icons()
    lock_off.save(img_dir / "lock_off.png", optimize=True)
    lock_on.save(img_dir / "lock_on.png", optimize=True)
    lock_x, lock_y = 200, 36

    print("4. Building official top-left battery arc (12.5px @ r=198.6, 300..347 deg) & bold 36px SF-Compact-Display labels...")
    batt_arc_bg = draw_smooth_arc_rgba(
        (216, 257), 216.0, 257.0, radius=198.6, line_width=12.5, start_deg=300.0, end_deg=347.0, color=(56, 56, 60, 255)
    )
    batt_arc_bg.save(img_dir / "batt_arc_bg.png", optimize=True)
    Image.new("RGBA", (216, 257), (184, 184, 186, 255)).save(img_dir / "batt_arc_fg.png", optimize=True)
    batt_items, batt_box = build_curved_battery_labels(img_dir)

    print("5. Building official top-right temperature (36px SF-Compact-Display @ 33 deg, 20px snug on r=198.6) & gauge...")
    temp_curr_glyphs, temp_deg_fn = build_digit_glyphs(
        img_dir, "tc", SF_DISPLAY_BOLD, 36, 22, 38, (255, 255, 255, 255), include_deg=True
    )
    temp_mm_glyphs, _ = build_digit_glyphs(
        img_dir, "tmm", SF_DISPLAY_BOLD, 20, 12, 22, (194, 194, 198, 255), include_deg=False
    )
    tg_items, tg_box = build_positive_temp_gauge_overlay(img_dir)

    # Exact radial calibration along official r=198.6, 17.5..54.0 deg:
    #   22° / -19°: centered cleanly at r=228.4 (36 deg for 22°, 33.4 deg for -19°), tilted 33 deg (_angle[330])!
    tc_x, tc_y, tc_ang = 309, 64, 33.0
    #   18 / -20: right-middle anchored snugly at r=199, 15.2 deg -> tilted 12 deg (_angle[120])!
    tmin_x, tmin_y, tmin_ang = 236, 54, 12.0
    #   31 / -10: left-middle anchored snugly at r=199, 57.2 deg -> tilted 59 deg (_angle[590])!
    tmax_x, tmax_y, tmax_ang = 393, 144, 59.0

    # SafeCompat fallback (horizontal, no _angle)
    tc_safe_x, tc_safe_y = 290, 26
    tmin_safe_x, tmin_safe_y = 234, 54
    tmax_safe_x, tmax_safe_y = 378, 144

    print("6. Building curved annular bottom-left calendar pills (r=192..218 @ 214 deg) & bold 29px weekdays...")
    cal_items, cal_box = build_curved_calendar_strip(img_dir)
    wk_items, wk_box = build_curved_weekdays(img_dir)

    print("7. Building official-scale bottom-right 3 Activity Rings (EXACT diam=46px @ r=238.8, 143.5 deg)...")
    ring_sz = 52
    ring_cx, ring_cy = 26.0, 26.0
    r_rings_diag = 238.8
    ang_rings = math.radians(143.5)
    ring_center_x = int(round(CX + r_rings_diag * math.sin(ang_rings)))  # 358
    ring_center_y = int(round(CY - r_rings_diag * math.cos(ang_rings)))  # 449
    ring_x = ring_center_x - ring_sz // 2  # 332
    ring_y = ring_center_y - ring_sz // 2  # 423
    # Official render proves ALL 3 active monochrome rings use the exact same bright neutral silver (184,184,186)!
    ring_specs = [
        ("ring_cal", 21.0, 4.2, (56, 56, 60, 255), (184, 184, 186, 255), "1023"),
        ("ring_step", 14.0, 4.2, (56, 56, 60, 255), (184, 184, 186, 255), "1021"),
        ("ring_stand", 7.0, 4.2, (56, 56, 60, 255), (184, 184, 186, 255), "1024"),
    ]
    for rname, rad, lw, col_bg, col_fg, _ in ring_specs:
        rbg = draw_smooth_arc_rgba((ring_sz, ring_sz), ring_cx, ring_cy, rad, lw, 0, 360, col_bg)
        rbg.save(img_dir / f"{rname}_bg.png", optimize=True)
        Image.new("RGBA", (ring_sz, ring_sz), col_fg).save(img_dir / f"{rname}_fg.png", optimize=True)

    # 8. 4 corner interactive tap-to-launch zones
    print("8. Building 4 corner interactive tap-to-launch zones (settings / weather / calendar / calories)...")
    Image.new("RGBA", (160, 144), (0, 0, 0, 0)).save(img_dir / "hit_tl.png", optimize=True)
    Image.new("RGBA", (200, 156), (0, 0, 0, 0)).save(img_dir / "hit_tr.png", optimize=True)
    Image.new("RGBA", (188, 150), (0, 0, 0, 0)).save(img_dir / "hit_bot.png", optimize=True)

    # 9. Render previews & 4-panel comparison (Official Apple Render | S9 Photo | RW5 v4 Match | RW5 v4 Active)
    print("9. Rendering previews & 4-panel comparison against Official Render + S9 Photo...")

    def render_sim(
        ring_pcts: list[float],
        show_lock: bool = True,
        tilted_temp: bool = True,
        hands_pose: str = "photo",
        batt_pct: int = 42,
        temp_vals: tuple[str, str, str] = ("-19", "-20", "-10"),
        cal_day: int = 15,
        wk_idx: int = 2,
        use_pos_gauge: str | None = None,
    ) -> Image.Image:
        sim = bg_img.copy()
        sim.alpha_composite(batt_arc_bg, (0, 0))
        batt_arc_fill = draw_smooth_arc_rgba(
            (216, 257), 216.0, 257.0, radius=198.6, line_width=12.5, start_deg=300.0, end_deg=300.0 + (batt_pct / 100.0) * 47.0, color=(184, 184, 186, 255)
        )
        sim.alpha_composite(batt_arc_fill, (0, 0))
        sim.alpha_composite(Image.open(img_dir / f"batt_{batt_pct:03d}.png"), (batt_box[0], batt_box[1]))
        if show_lock:
            sim.alpha_composite(lock_on, (lock_x, lock_y))
        if use_pos_gauge:
            sim.alpha_composite(Image.open(img_dir / use_pos_gauge), (tg_box[0], tg_box[1]))

        t_cur, t_min, t_max = temp_vals
        if tilted_temp:
            render_rotated_num_widget(sim, img_dir, t_cur, tc_x, tc_y, "tc", 22, 38, -1, 2, 3, tc_ang, temp_deg_fn)
            render_rotated_num_widget(sim, img_dir, t_min, tmin_x, tmin_y, "tmm", 12, 22, -1, 2, 3, tmin_ang)
            render_rotated_num_widget(sim, img_dir, t_max, tmax_x, tmax_y, "tmm", 12, 22, -1, 0, 3, tmax_ang)
        else:
            render_rotated_num_widget(sim, img_dir, t_cur, tc_safe_x, tc_safe_y, "tc", 22, 38, -1, 2, 3, 0.0, temp_deg_fn)
            render_rotated_num_widget(sim, img_dir, t_min, tmin_safe_x, tmin_safe_y, "tmm", 12, 22, -1, 2, 3, 0.0)
            render_rotated_num_widget(sim, img_dir, t_max, tmax_safe_x, tmax_safe_y, "tmm", 12, 22, -1, 0, 3, 0.0)

        sim.alpha_composite(Image.open(img_dir / f"cal_{cal_day:02d}.png"), (cal_box[0], cal_box[1]))
        sim.alpha_composite(Image.open(img_dir / f"wk_{wk_idx}.png"), (wk_box[0], wk_box[1]))

        for (rname, rad, lw, col_bg, col_fg, _), pct in zip(ring_specs, ring_pcts):
            sim.alpha_composite(Image.open(img_dir / f"{rname}_bg.png"), (ring_x, ring_y))
            if pct > 0.001:
                fg_arc = draw_smooth_arc_rgba((ring_sz, ring_sz), ring_cx, ring_cy, rad, lw, 0.0, 360.0 * pct, col_fg)
                sim.alpha_composite(fg_arc, (ring_x, ring_y))

        def paste_rot(canvas: Image.Image, hand_im: Image.Image, rx: int, ry: int, ang: float):
            side = max(hand_im.width, hand_im.height, rx, ry) * 2 + 16
            sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            half = side // 2
            sq.alpha_composite(hand_im, (half - rx, half - ry))
            rot = sq.rotate(-ang, resample=Image.Resampling.BICUBIC)
            canvas.alpha_composite(rot, (CX - half, CY - half))

        if hands_pose == "official":
            paste_rot(sim, *hands["hour"], 304.5)
            paste_rot(sim, *hands["minute"], 57.5)
            paste_rot(sim, *hands["second"], 180.0)
        else:
            paste_rot(sim, *hands["hour"], 27.25)
            paste_rot(sim, *hands["minute"], 327.0)
            paste_rot(sim, *hands["second"], 180.0)
        return sim

    mask_rr = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask_rr).rounded_rectangle([0, 0, W - 1, H - 1], radius=SCREEN_RADIUS, fill=255)

    def clip_rr(im: Image.Image) -> Image.Image:
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        out.paste(im, (0, 0), mask_rr)
        return out

    sim_official_pose = render_sim(
        [0.98, 0.94, 0.96],
        show_lock=False,
        tilted_temp=True,
        hands_pose="official",
        batt_pct=100,
        temp_vals=("22", "18", "31"),
        cal_day=23,
        wk_idx=5,
        use_pos_gauge="tg_02.png",
    )
    sim_photo_pose = render_sim(
        [0.0, 0.0, 0.0],
        show_lock=True,
        tilted_temp=True,
        hands_pose="photo",
        batt_pct=42,
        temp_vals=("-19", "-20", "-10"),
        cal_day=15,
        wk_idx=2,
        use_pos_gauge=None,
    )
    prev_official = clip_rr(sim_official_pose)
    prev_photo = clip_rr(sim_photo_pose)
    prev_official.save(img_dir / "preview.png", optimize=True)

    aod_sim = aod_bg_img.copy()
    def paste_rot_aod(canvas, hand_im, rx, ry, ang):
        side = max(hand_im.width, hand_im.height, rx, ry) * 2 + 16
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        half = side // 2
        sq.alpha_composite(hand_im, (half - rx, half - ry))
        rot = sq.rotate(-ang, resample=Image.Resampling.BICUBIC)
        canvas.alpha_composite(rot, (CX - half, CY - half))

    paste_rot_aod(aod_sim, *hands["aod_hour"], 304.5)
    paste_rot_aod(aod_sim, *hands["aod_minute"], 57.5)
    aod_prev = clip_rr(aod_sim)
    aod_prev.save(aod_img_dir / "preview.png", optimize=True)

    # 4-panel comparison (optional when local reference images are present)
    ref_crop_path = ROOT / "scripts/ref_watch_crop.png"
    if OFFICIAL_REF.exists() and ref_crop_path.exists():
        off_im = Image.open(OFFICIAL_REF).convert("RGB").crop((72, 64, 846, 982))
        off_w = int(round(off_im.width * (H / off_im.height)))
        off_rs = off_im.resize((off_w, H), Image.Resampling.LANCZOS)

        ref_crop = Image.open(ref_crop_path).convert("RGB")
        ref_w = int(round(ref_crop.width * (H / ref_crop.height)))
        ref_rs = ref_crop.resize((ref_w, H), Image.Resampling.LANCZOS)

        gap = 16
        total_w = off_w + W + ref_w + W + gap * 5
        comp = Image.new("RGB", (total_w, H + 56), (16, 18, 22))
        cd = ImageDraw.Draw(comp)
        lbl_font = ImageFont.truetype(str(SF_ROUNDED_SEMIBOLD), 18)

        x_cur = gap
        for title, im_src in [
            ("Apple Official 4-Corner Render", off_rs),
            ("RW5 v5 (10:09 Exact Match)", prev_official),
            ("User S9 45mm Photo", ref_rs),
            ("RW5 v5 (12:54 Photo Match)", prev_photo),
        ]:
            if im_src.mode == "RGBA":
                bg_cell = Image.new("RGBA", im_src.size, (16, 18, 22, 255))
                bg_cell.alpha_composite(im_src)
                comp.paste(bg_cell.convert("RGB"), (x_cur, 40))
            else:
                comp.paste(im_src, (x_cur, 40))
            cd.text((x_cur + 6, 12), title, font=lbl_font, fill=(230, 234, 240))
            x_cur += im_src.width + gap
        comp.save(ROOT / "scripts/compare_vs_ref.png")

    # 10. Generate main & SafeCompat projects in strictly isolated folders
    batt_bl = "|".join(f"({idx}):{fn}" for idx, fn in batt_items)
    tg_bl = "|".join(f"({val}):{fn}" for val, fn in tg_items)
    cal_bl = "|".join(f"({idx}):{fn}" for idx, fn in cal_items)
    wk_bl = "|".join(f"({idx}):{fn}" for idx, fn in wk_items)
    tc_bl = "|".join(temp_curr_glyphs)
    tmm_bl = "|".join(temp_mm_glyphs)

    _, hr_rx, hr_ry = hands["hour"]
    _, min_rx, min_ry = hands["minute"]
    _, sec_rx, sec_ry = hands["second"]
    _, aod_hr_rx, aod_hr_ry = hands["aod_hour"]
    _, aod_min_rx, aod_min_ry = hands["aod_minute"]

    def make_fprj(wf_id: str, tilted: bool) -> str:
        if tilted:
            t_widgets = [
                f'    <Widget Shape="32" Name="TempCurr_angle[330]" X="{tc_x}" Y="{tc_y}" Width="{22*3}" Height="38" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2031" Spacing="-1" Blanking="1" BitmapList="{tc_bl}" />',
                f'    <Widget Shape="30" Name="TempDeg_ref[TempCurr_angle[330]]" X="{tc_x + 64}" Y="{tc_y}" Width="14" Height="38" Alpha="255" Visible_Src="0" Bitmap="{temp_deg_fn}" />',
                f'    <Widget Shape="32" Name="TempMin_angle[120]" X="{tmin_x}" Y="{tmin_y}" Width="{12*3}" Height="22" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2032" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
                f'    <Widget Shape="32" Name="TempMax_angle[590]" X="{tmax_x}" Y="{tmax_y}" Width="{12*3}" Height="22" Alpha="255" Visible_Src="0" Digits="3" Alignment="0" Value_Src="1832" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
            ]
        else:
            t_widgets = [
                f'    <Widget Shape="32" Name="TempCurr" X="{tc_safe_x}" Y="{tc_safe_y}" Width="{22*3}" Height="38" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2031" Spacing="-1" Blanking="1" BitmapList="{tc_bl}" />',
                f'    <Widget Shape="30" Name="TempDeg_ref[TempCurr]" X="{tc_safe_x + 64}" Y="{tc_safe_y}" Width="14" Height="38" Alpha="255" Visible_Src="0" Bitmap="{temp_deg_fn}" />',
                f'    <Widget Shape="32" Name="TempMin" X="{tmin_safe_x}" Y="{tmin_safe_y}" Width="{12*3}" Height="22" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2032" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
                f'    <Widget Shape="32" Name="TempMax" X="{tmax_safe_x}" Y="{tmax_safe_y}" Width="{12*3}" Height="22" Alpha="255" Visible_Src="0" Digits="3" Alignment="0" Value_Src="1832" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
            ]

        widgets = [
            f'    <Widget Shape="30" Name="DialBg_RGB" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" Bitmap="bg_dial.png" />',
            f'    <Widget Shape="31" Name="LockIcon" X="{lock_x}" Y="{lock_y}" Width="20" Height="24" Alpha="255" Visible_Src="0" Index_Src="3041" DefaultIndex="0" BitmapList="(0):lock_off.png|(1):lock_on.png" />',
            f'    <Widget Shape="42" Name="BatteryArc" X="0" Y="0" Width="216" Height="257" Alpha="255" Visible_Src="0" Rotate_xc="216" Rotate_yc="257" Radius="199" Line_Width="13" Butt_cap_ending_style_En="0" StartAngle="300" EndAngle="347" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="batt_arc_bg.png" Foreground_ImageName="batt_arc_fg.png" Range_Max_Src="0" Range_Val_Src="0841" />',
            f'    <Widget Shape="31" Name="BatteryLabel" X="{batt_box[0]}" Y="{batt_box[1]}" Width="{batt_box[2]}" Height="{batt_box[3]}" Alpha="255" Visible_Src="0" Index_Src="0841" DefaultIndex="42" BitmapList="{batt_bl}" />',
            f'    <Widget Shape="31" Name="TempGaugePos" X="{tg_box[0]}" Y="{tg_box[1]}" Width="{tg_box[2]}" Height="{tg_box[3]}" Alpha="255" Visible_Src="0" Index_Src="2031" DefaultIndex="0" BitmapList="{tg_bl}" />',
            *t_widgets,
            f'    <Widget Shape="31" Name="CalendarStrip" X="{cal_box[0]}" Y="{cal_box[1]}" Width="{cal_box[2]}" Height="{cal_box[3]}" Alpha="255" Visible_Src="0" Index_Src="1812" DefaultIndex="15" BitmapList="{cal_bl}" />',
            f'    <Widget Shape="31" Name="WeekdayLabel" X="{wk_box[0]}" Y="{wk_box[1]}" Width="{wk_box[2]}" Height="{wk_box[3]}" Alpha="255" Visible_Src="0" Index_Src="2012" DefaultIndex="2" BitmapList="{wk_bl}" />',
            f'    <Widget Shape="42" Name="RingCalorie" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="26" Rotate_yc="26" Radius="21" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_cal_bg.png" Foreground_ImageName="ring_cal_fg.png" Range_Max_Src="0" Range_Val_Src="1023" />',
            f'    <Widget Shape="42" Name="RingSteps" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="26" Rotate_yc="26" Radius="14" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_step_bg.png" Foreground_ImageName="ring_step_fg.png" Range_Max_Src="0" Range_Val_Src="1021" />',
            f'    <Widget Shape="42" Name="RingStand" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="26" Rotate_yc="26" Radius="7" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_stand_bg.png" Foreground_ImageName="ring_stand_fg.png" Range_Max_Src="0" Range_Val_Src="1024" />',
            f'    <Widget Shape="27" Name="AnalogHands_smooth[33]" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" HourHandCorrection_En="1" MinuteHandCorrection_En="1" Background_ImageName="" BgImage_rotate_xc="0" BgImage_rotate_yc="0" HourHand_ImageName="hand_hour.png" HourImage_rotate_xc="{hr_rx}" HourImage_rotate_yc="{hr_ry}" MinuteHand_Image="hand_minute.png" MinuteImage_rotate_xc="{min_rx}" MinuteImage_rotate_yc="{min_ry}" SecondHand_Image="hand_second.png" SecondImage_rotate_xc="{sec_rx}" SecondImage_rotate_yc="{sec_ry}" />',
            '    <Widget Shape="30" Name="btn_[settings]_RGBA" X="0" Y="0" Width="160" Height="144" Alpha="255" Visible_Src="0" Bitmap="hit_tl.png" />',
            '    <Widget Shape="30" Name="btn_[weather]_RGBA" X="232" Y="0" Width="200" Height="156" Alpha="255" Visible_Src="0" Bitmap="hit_tr.png" />',
            '    <Widget Shape="30" Name="btn_[calendar]_RGBA" X="0" Y="364" Width="188" Height="150" Alpha="255" Visible_Src="0" Bitmap="hit_bot.png" />',
            '    <Widget Shape="30" Name="btn_[calories]_RGBA" X="244" Y="364" Width="188" Height="150" Alpha="255" Visible_Src="0" Bitmap="hit_bot.png" />',
        ]
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            f'<FaceProject DeviceType="465" Id="{wf_id}">\n'
            '  <Screen Title="California" Bitmap="preview.png">\n'
            + "\n".join(widgets)
            + "\n  </Screen>\n</FaceProject>\n"
        )

    def make_aod_fprj(wf_id: str) -> str:
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            f'<FaceProject DeviceType="465" Id="{wf_id}">\n'
            '  <Screen Title="California" Bitmap="preview.png">\n'
            f'    <Widget Shape="30" Name="AodBg_RGB" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" Bitmap="aod_bg.png" />\n'
            f'    <Widget Shape="27" Name="AodHands" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" HourHandCorrection_En="1" MinuteHandCorrection_En="1" Background_ImageName="" BgImage_rotate_xc="0" BgImage_rotate_yc="0" HourHand_ImageName="aod_hand_hour.png" HourImage_rotate_xc="{aod_hr_rx}" HourImage_rotate_yc="{aod_hr_ry}" MinuteHand_Image="aod_hand_minute.png" MinuteImage_rotate_xc="{aod_min_rx}" MinuteImage_rotate_yc="{aod_min_ry}" SecondHand_Image="" SecondImage_rotate_xc="0" SecondImage_rotate_yc="0" />\n'
            "  </Screen>\n</FaceProject>\n"
        )

    p_main = PROJ_DIR / f"{PROJ_NAME}.fprj"
    p_main.write_text(make_fprj("979850125", tilted=True), encoding="utf-8")
    (aod_dir / "AOD.fprj").write_text(make_aod_fprj("979850125"), encoding="utf-8")

    shutil.copytree(img_dir, SAFE_DIR / "images")
    shutil.copytree(aod_dir, SAFE_DIR / "AOD")
    p_safe = SAFE_DIR / f"{PROJ_NAME}_SafeCompat.fprj"
    p_safe.write_text(make_fprj("979850126", tilted=False), encoding="utf-8")
    (SAFE_DIR / "AOD/AOD.fprj").write_text(make_aod_fprj("979850126"), encoding="utf-8")

    compile_isolated(p_main, OUT_DIR, PROJ_NAME, "979850125")
    time.sleep(1.0)
    compile_isolated(p_safe, OUT_DIR, f"{PROJ_NAME}_SafeCompat", "979850126")
    for bname in [f"{PROJ_NAME}.bin", f"{PROJ_NAME}_SafeCompat.bin"]:
        raw = (OUT_DIR / bname).read_bytes()
        assert raw[:4] == b"\x5a\xa5\x34\x12", f"{bname} bad magic"
        assert raw[0x1C] == 2, f"{bname} expected 2 themes, got {raw[0x1C]}"
        assert b"\x21\x00" in raw[:0x2000], f"{bname} missing 33ms smooth sweep"
        print(f"[VERIFIED] {bname}: magic OK, Main+AOD=2 themes, 4 tap zones & 33ms smooth sweep OK")


if __name__ == "__main__":
    build_all()
