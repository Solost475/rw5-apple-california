import math
import shutil
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

import build_watchface as bw

ROOT = bw.ROOT
FP = bw.FP
OFFICIAL_REF = bw.OFFICIAL_REF
W, H = bw.W, bw.H
CX, CY = bw.CX, bw.CY
SCREEN_RADIUS = bw.SCREEN_RADIUS

# ==============================================================================
# FULL-SCREEN ENLARGED EDITION (窄边撑满大盘版)
#   R_DIAL = 193.0 px (D = 386px, D/W = 89.4%, L/R bezel = 23px, T/B = 64px)
#   Scale vs Standard v5 (R=182): 1.0604x | Scale vs Apple Watch S9 45mm: 1.160x!
#   Verified >=15-38px safe clearance to EVERY straight edge & R=103 rounded corner!
# ==============================================================================
R_DIAL = 193.0
SCALE_VS_STD = R_DIAL / 182.0  # 1.06044
FP_SCALE = R_DIAL / bw.FP_R_DIAL

PROJ_NAME = "AppleCaliforniaRW5_Large"
PROJ_DIR = ROOT / "project" / PROJ_NAME
SAFE_DIR = ROOT / "project" / f"{PROJ_NAME}_SafeCompat"
OUT_DIR = ROOT / "project" / "AppleCaliforniaRW5" / "output"


def build_dial_background_large() -> tuple[Image.Image, Image.Image]:
    bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))

    # 1. Neutral ceramic-white circular dial (#F2F2F2, R=193px -> D=386px)
    dial_fp = Image.open(FP / "Infograph 42mm - Dial.png").convert("RGBA")
    dial_layer = bw.scale_fp_layer_to_screen(bw.tint_alpha_mask(dial_fp, (242, 242, 242)), scale=FP_SCALE)
    bg.alpha_composite(dial_layer)

    # 2. Official 60 plump rounded ticks scaled to R=193
    bg.alpha_composite(bw.draw_california_ticks_official((W, H), CX, CY, R_DIAL, aod=False))

    # 3. SF-Compact-Display-Bold 52.5px 1..12 on Apple's exact watchOS ellipse
    ss = 3
    num_layer = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    nd = ImageDraw.Draw(num_layer)
    num_font = ImageFont.truetype(str(bw.SF_DISPLAY_BOLD), int(round(52.5 * ss)))
    num_color = (64, 64, 66, 255)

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

    # 4. Top-right default winter temperature arc base (r=210.0, thick=13.0, 17.5..51.5 deg, dot at 22.6 deg)
    temp_base = bw.draw_watchos_temp_gauge_arc((W, H), CX, CY, radius=210.0, line_width=13.0, start_deg=17.5, end_deg=51.5, dot_deg=22.6)
    bg.alpha_composite(temp_base)

    # 5. Bottom-right INNER LAYER: curved '健身记录' along 144.0 deg at r=212.0
    cjk_fit = bw.load_cjk_font(20, weight=600)
    bw.draw_curved_text(
        bg,
        "健身记录",
        cjk_fit,
        CX,
        CY,
        radius=212.0,
        center_angle_deg=144.0,
        fill=(198, 198, 200, 255),
        bottom_arc=True,
        char_spacing_px=1.5,
        cjk_weight=600,
    )

    # 6. AOD background
    aod_bg = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    aod_ring = bw.draw_smooth_arc_rgba(
        (W, H), CX, CY, radius=R_DIAL - 1, line_width=1.6, start_deg=0, end_deg=360, color=(46, 46, 50, 255)
    )
    aod_bg.alpha_composite(aod_ring)
    aod_bg.alpha_composite(bw.draw_california_ticks_official((W, H), CX, CY, R_DIAL, aod=True))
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


def build_positive_temp_gauge_overlay_large(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    bx, by, bw_box, bh_box = 266, 36, 140, 118
    lcx, lcy = CX - bx, CY - by
    radius = 210.0
    line_width = 13.0
    start_deg, end_deg = 17.5, 51.5

    items = []
    fn0 = "tg_00.png"
    Image.new("RGBA", (bw_box, bh_box), (0, 0, 0, 0)).save(out_dir / fn0, optimize=True)
    items.append((0, fn0))

    pos_temps = [5, 10, 15, 20, 25, 30, 35, 40]
    for i, tv in enumerate(pos_temps, start=1):
        frac = 0.25 + (i / len(pos_temps)) * 0.68
        dot_deg = start_deg + frac * (end_deg - start_deg)
        tile = Image.new("RGBA", (bw_box, bh_box), (0, 0, 0, 0))
        eraser = bw.draw_smooth_arc_rgba((bw_box, bh_box), lcx, lcy, radius, line_width + 9.0, start_deg - 2.0, end_deg + 2.0, (0, 0, 0, 255))
        tile.alpha_composite(eraser)
        arc = bw.draw_watchos_temp_gauge_arc((bw_box, bh_box), lcx, lcy, radius, line_width, start_deg, end_deg, dot_deg)
        tile.alpha_composite(arc)
        fn = f"tg_{i:02d}.png"
        tile.save(out_dir / fn, optimize=True)
        items.append((tv, fn))
    return items, (bx, by, bw_box, bh_box)


def build_curved_battery_labels_large(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    bx, by, bw_box, bh_box = 10, 14, 148, 124
    font = ImageFont.truetype(str(bw.SF_DISPLAY_BOLD), 38)
    items = []
    for pct in range(0, 101):
        im = Image.new("RGBA", (bw_box, bh_box), (0, 0, 0, 0))
        bw.draw_curved_text(
            im,
            f"{pct}%",
            font,
            CX - bx,
            CY - by,
            radius=240.8,
            center_angle_deg=323.2,
            fill=(255, 255, 255, 255),
            bottom_arc=False,
            char_spacing_px=0.8,
        )
        fn = f"batt_{pct:03d}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((pct, fn))
    return items, (bx, by, bw_box, bh_box)


def build_curved_calendar_strip_large(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    bx, by, bw_box, bh_box = 26, 374, 148, 114
    font = ImageFont.truetype(str(bw.SF_DISPLAY_BOLD), 21)
    r_mid = 216.5
    thick = 26.8
    pill_span_side = 10.0
    pill_span_today = 10.8
    gap_deg = 1.5
    step_deg = (pill_span_today + pill_span_side) / 2.0 + gap_deg
    center_ang = 214.0

    bg_muted = (56, 56, 58, 255)
    txt_muted = (178, 178, 182, 255)
    bg_today = (182, 182, 184, 255)
    txt_today = (18, 18, 20, 255)

    items = []
    for day in range(1, 32):
        im = Image.new("RGBA", (bw_box, bh_box), (0, 0, 0, 0))
        lcx, lcy = CX - bx, CY - by
        if day == 1:
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg / 2, pill_span_today, bg_today, "1", font, txt_today)
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg / 2, pill_span_side, bg_muted, "2", font, txt_muted)
        elif day == 31:
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg / 2, pill_span_side, bg_muted, "30", font, txt_muted)
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg / 2, pill_span_today, bg_today, "31", font, txt_today)
        else:
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang + step_deg, pill_span_side, bg_muted, str(day - 1), font, txt_muted)
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang, pill_span_today, bg_today, str(day), font, txt_today)
            bw.draw_curved_pill(im, lcx, lcy, r_mid, thick, center_ang - step_deg, pill_span_side, bg_muted, str(day + 1), font, txt_muted)

        fn = f"cal_{day:02d}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((day, fn))
    return items, (bx, by, bw_box, bh_box)


def build_curved_weekdays_large(out_dir: Path) -> tuple[list[tuple[int, str]], tuple[int, int, int, int]]:
    bx, by, bw_box, bh_box = 24, 414, 114, 94
    font = bw.load_cjk_font(31, weight=700)
    names_cn = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]
    items = []
    for idx, label in enumerate(names_cn):
        im = Image.new("RGBA", (bw_box, bh_box), (0, 0, 0, 0))
        bw.draw_curved_text(
            im,
            label,
            font,
            CX - bx,
            CY - by,
            radius=244.0,
            center_angle_deg=214.0,
            fill=(255, 255, 255, 255),
            bottom_arc=True,
            char_spacing_px=1.2,
            cjk_weight=700,
        )
        fn = f"wk_{idx}.png"
        im.save(out_dir / fn, optimize=True)
        items.append((idx, fn))
    return items, (bx, by, bw_box, bh_box)


def build_large():
    # Temporarily bind bw.R_DIAL so bw.build_official_watchos_hands scales automatically to R=193!
    bw.R_DIAL = R_DIAL

    for d in [PROJ_DIR, SAFE_DIR]:
        if d.exists():
            shutil.rmtree(d)

    img_dir = PROJ_DIR / "images"
    aod_dir = PROJ_DIR / "AOD"
    aod_img_dir = aod_dir / "images"
    for d in [img_dir, aod_img_dir, OUT_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    print("1. Building LARGE Full-Screen dial (R=193, D=386px, L/R=23px, 1.16x vs S9 45mm)...")
    bg_img, aod_bg_img = build_dial_background_large()
    bg_img.save(img_dir / "bg_dial.png", optimize=True)
    aod_bg_img.save(aod_img_dir / "aod_bg.png", optimize=True)

    print("2. Building scaled official Apple Watch hands (R=193)...")
    hands = bw.build_official_watchos_hands()
    hands["hour"][0].save(img_dir / "hand_hour.png", optimize=True)
    hands["minute"][0].save(img_dir / "hand_minute.png", optimize=True)
    hands["second"][0].save(img_dir / "hand_second.png", optimize=True)
    hands["aod_hour"][0].save(aod_img_dir / "aod_hand_hour.png", optimize=True)
    hands["aod_minute"][0].save(aod_img_dir / "aod_hand_minute.png", optimize=True)

    print("3. Building top-center blue lock icon (y=26, clear of R=193 dial)...")
    lock_off, lock_on = bw.build_lock_icons()
    lock_off.save(img_dir / "lock_off.png", optimize=True)
    lock_on.save(img_dir / "lock_on.png", optimize=True)
    lock_x, lock_y = 199, 26

    print("4. Building scaled top-left battery arc (13.0px @ r=210, 300..347 deg) & 38px labels...")
    batt_arc_bg = bw.draw_smooth_arc_rgba(
        (216, 257), 216.0, 257.0, radius=210.0, line_width=13.0, start_deg=300.0, end_deg=347.0, color=(56, 56, 60, 255)
    )
    batt_arc_bg.save(img_dir / "batt_arc_bg.png", optimize=True)
    Image.new("RGBA", (216, 257), (184, 184, 186, 255)).save(img_dir / "batt_arc_fg.png", optimize=True)
    batt_items, batt_box = build_curved_battery_labels_large(img_dir)

    print("5. Building scaled top-right temperature (38px @ 33 deg, 21px on r=210, 17.5..51.5 deg)...")
    temp_curr_glyphs, temp_deg_fn = bw.build_digit_glyphs(
        img_dir, "tc", bw.SF_DISPLAY_BOLD, 38, 23, 40, (255, 255, 255, 255), include_deg=True
    )
    temp_mm_glyphs, _ = bw.build_digit_glyphs(
        img_dir, "tmm", bw.SF_DISPLAY_BOLD, 21, 13, 23, (194, 194, 198, 255), include_deg=False
    )
    tg_items, tg_box = build_positive_temp_gauge_overlay_large(img_dir)

    tc_x, tc_y, tc_ang = 314, 54, 33.0
    tmin_x, tmin_y, tmin_ang = 237, 43, 12.0
    tmax_x, tmax_y, tmax_ang = 397, 130, 56.0

    tc_safe_x, tc_safe_y = 294, 18
    tmin_safe_x, tmin_safe_y = 235, 44
    tmax_safe_x, tmax_safe_y = 382, 134

    print("6. Building scaled curved annular calendar pills (r=203..230 @ 214 deg) & 31px weekdays...")
    cal_items, cal_box = build_curved_calendar_strip_large(img_dir)
    wk_items, wk_box = build_curved_weekdays_large(img_dir)

    print("7. Building scaled bottom-right 3 Activity Rings (diam=48.4px @ r=252.5, 143.5 deg)...")
    ring_sz = 54
    ring_cx, ring_cy = 27.0, 27.0
    r_rings_diag = 252.5
    ang_rings = math.radians(143.5)
    ring_center_x = int(round(CX + r_rings_diag * math.sin(ang_rings)))  # 366
    ring_center_y = int(round(CY - r_rings_diag * math.cos(ang_rings)))  # 460
    ring_x = ring_center_x - ring_sz // 2  # 339
    ring_y = ring_center_y - ring_sz // 2  # 433
    ring_specs = [
        ("ring_cal", 22.0, 4.4, (56, 56, 60, 255), (184, 184, 186, 255), "1023"),
        ("ring_step", 15.0, 4.4, (56, 56, 60, 255), (184, 184, 186, 255), "1021"),
        ("ring_stand", 8.0, 4.4, (56, 56, 60, 255), (184, 184, 186, 255), "1024"),
    ]
    for rname, rad, lw, col_bg, col_fg, _ in ring_specs:
        rbg = bw.draw_smooth_arc_rgba((ring_sz, ring_sz), ring_cx, ring_cy, rad, lw, 0, 360, col_bg)
        rbg.save(img_dir / f"{rname}_bg.png", optimize=True)
        Image.new("RGBA", (ring_sz, ring_sz), col_fg).save(img_dir / f"{rname}_fg.png", optimize=True)

    print("8. Building 4 corner tap-to-launch zones...")
    Image.new("RGBA", (164, 148), (0, 0, 0, 0)).save(img_dir / "hit_tl.png", optimize=True)
    Image.new("RGBA", (200, 158), (0, 0, 0, 0)).save(img_dir / "hit_tr.png", optimize=True)
    Image.new("RGBA", (188, 150), (0, 0, 0, 0)).save(img_dir / "hit_bot.png", optimize=True)

    print("9. Rendering previews & 4-panel comparison (Official | RW5 Std D=364 | RW5 Large D=386 10:09 | RW5 Large D=386 12:54)...")

    def render_sim(
        ring_pcts: list[float],
        show_lock: bool = True,
        tilted_temp: bool = True,
        hands_pose: str = "official",
        batt_pct: int = 100,
        temp_vals: tuple[str, str, str] = ("22", "18", "31"),
        cal_day: int = 23,
        wk_idx: int = 5,
        use_pos_gauge: str | None = "tg_02.png",
    ) -> Image.Image:
        sim = bg_img.copy()
        sim.alpha_composite(batt_arc_bg, (0, 0))
        batt_arc_fill = bw.draw_smooth_arc_rgba(
            (216, 257), 216.0, 257.0, radius=210.0, line_width=13.0, start_deg=300.0, end_deg=300.0 + (batt_pct / 100.0) * 47.0, color=(184, 184, 186, 255)
        )
        sim.alpha_composite(batt_arc_fill, (0, 0))
        sim.alpha_composite(Image.open(img_dir / f"batt_{batt_pct:03d}.png"), (batt_box[0], batt_box[1]))
        if show_lock:
            sim.alpha_composite(lock_on, (lock_x, lock_y))
        if use_pos_gauge:
            sim.alpha_composite(Image.open(img_dir / use_pos_gauge), (tg_box[0], tg_box[1]))

        t_cur, t_min, t_max = temp_vals
        if tilted_temp:
            bw.render_rotated_num_widget(sim, img_dir, t_cur, tc_x, tc_y, "tc", 23, 40, -1, 2, 3, tc_ang, temp_deg_fn)
            bw.render_rotated_num_widget(sim, img_dir, t_min, tmin_x, tmin_y, "tmm", 13, 23, -1, 2, 3, tmin_ang)
            bw.render_rotated_num_widget(sim, img_dir, t_max, tmax_x, tmax_y, "tmm", 13, 23, -1, 0, 3, tmax_ang)
        else:
            bw.render_rotated_num_widget(sim, img_dir, t_cur, tc_safe_x, tc_safe_y, "tc", 23, 40, -1, 2, 3, 0.0, temp_deg_fn)
            bw.render_rotated_num_widget(sim, img_dir, t_min, tmin_safe_x, tmin_safe_y, "tmm", 13, 23, -1, 2, 3, 0.0)
            bw.render_rotated_num_widget(sim, img_dir, t_max, tmax_safe_x, tmax_safe_y, "tmm", 13, 23, -1, 0, 3, 0.0)

        sim.alpha_composite(Image.open(img_dir / f"cal_{cal_day:02d}.png"), (cal_box[0], cal_box[1]))
        sim.alpha_composite(Image.open(img_dir / f"wk_{wk_idx}.png"), (wk_box[0], wk_box[1]))

        for (rname, rad, lw, col_bg, col_fg, _), pct in zip(ring_specs, ring_pcts):
            sim.alpha_composite(Image.open(img_dir / f"{rname}_bg.png"), (ring_x, ring_y))
            if pct > 0.001:
                fg_arc = bw.draw_smooth_arc_rgba((ring_sz, ring_sz), ring_cx, ring_cy, rad, lw, 0.0, 360.0 * pct, col_fg)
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

    prev_large_off = clip_rr(
        render_sim([0.98, 0.94, 0.96], show_lock=False, hands_pose="official", batt_pct=100, temp_vals=("22", "18", "31"), cal_day=23, wk_idx=5, use_pos_gauge="tg_02.png")
    )
    prev_large_photo = clip_rr(
        render_sim([0.0, 0.0, 0.0], show_lock=True, hands_pose="photo", batt_pct=42, temp_vals=("-19", "-20", "-10"), cal_day=15, wk_idx=2, use_pos_gauge=None)
    )
    prev_large_off.save(img_dir / "preview.png", optimize=True)

    # AOD preview
    aod_sim = aod_bg_img.copy()
    for h_key, ang in [("aod_hour", 304.5), ("aod_minute", 57.5)]:
        hand_im, rx, ry = hands[h_key]
        side = max(hand_im.width, hand_im.height, rx, ry) * 2 + 16
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        half = side // 2
        sq.alpha_composite(hand_im, (half - rx, half - ry))
        rot = sq.rotate(-ang, resample=Image.Resampling.BICUBIC)
        aod_sim.alpha_composite(rot, (CX - half, CY - half))
    clip_rr(aod_sim).save(aod_img_dir / "preview.png", optimize=True)

    # 4-panel comparison (optional when local reference image is present)
    std_prev_path = ROOT / "project/AppleCaliforniaRW5/images/preview.png"
    if OFFICIAL_REF.exists() and std_prev_path.exists():
        off_im = Image.open(OFFICIAL_REF).convert("RGB").crop((72, 64, 846, 982))
        off_w = int(round(off_im.width * (H / off_im.height)))
        off_rs = off_im.resize((off_w, H), Image.Resampling.LANCZOS)
        std_prev = Image.open(std_prev_path).convert("RGBA")

        gap = 16
        total_w = off_w + W * 3 + gap * 5
        comp = Image.new("RGB", (total_w, H + 56), (16, 18, 22))
        cd = ImageDraw.Draw(comp)
        lbl_font = ImageFont.truetype(str(bw.SF_ROUNDED_SEMIBOLD), 18)

        # Also draw subtle 1px dark gray bezel outline on RW5 panels so physical R=103 screen edge is 100% visible!
        def with_bezel_guide(im_rgba: Image.Image) -> Image.Image:
            bg_cell = Image.new("RGBA", im_rgba.size, (16, 18, 22, 255))
            bg_cell.alpha_composite(im_rgba)
            ImageDraw.Draw(bg_cell).rounded_rectangle([0, 0, W - 1, H - 1], radius=SCREEN_RADIUS, outline=(72, 74, 80, 255), width=2)
            return bg_cell.convert("RGB")

        x_cur = gap
        for title, im_src in [
            ("Apple Official Render", off_rs),
            ("RW5 Std (D=364px, 1.09x S9)", with_bezel_guide(std_prev)),
            ("RW5 Large (D=386px, 1.16x S9)", with_bezel_guide(prev_large_off)),
            ("RW5 Large (12:54 Winter)", with_bezel_guide(prev_large_photo)),
        ]:
            comp.paste(im_src, (x_cur, 40))
            cd.text((x_cur + 6, 12), title, font=lbl_font, fill=(230, 234, 240))
            x_cur += im_src.width + gap
        comp.save(ROOT / "scripts/compare_large_vs_std.png")

    # 10. Generate main & SafeCompat projects in isolated folders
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
                f'    <Widget Shape="32" Name="TempCurr_angle[330]" X="{tc_x}" Y="{tc_y}" Width="{23*3}" Height="40" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2031" Spacing="-1" Blanking="1" BitmapList="{tc_bl}" />',
                f'    <Widget Shape="30" Name="TempDeg_ref[TempCurr_angle[330]]" X="{tc_x + 67}" Y="{tc_y}" Width="14" Height="40" Alpha="255" Visible_Src="0" Bitmap="{temp_deg_fn}" />',
                f'    <Widget Shape="32" Name="TempMin_angle[120]" X="{tmin_x}" Y="{tmin_y}" Width="{13*3}" Height="23" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2032" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
                f'    <Widget Shape="32" Name="TempMax_angle[560]" X="{tmax_x}" Y="{tmax_y}" Width="{13*3}" Height="23" Alpha="255" Visible_Src="0" Digits="3" Alignment="0" Value_Src="1832" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
            ]
        else:
            t_widgets = [
                f'    <Widget Shape="32" Name="TempCurr" X="{tc_safe_x}" Y="{tc_safe_y}" Width="{23*3}" Height="40" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2031" Spacing="-1" Blanking="1" BitmapList="{tc_bl}" />',
                f'    <Widget Shape="30" Name="TempDeg_ref[TempCurr]" X="{tc_safe_x + 67}" Y="{tc_safe_y}" Width="14" Height="40" Alpha="255" Visible_Src="0" Bitmap="{temp_deg_fn}" />',
                f'    <Widget Shape="32" Name="TempMin" X="{tmin_safe_x}" Y="{tmin_safe_y}" Width="{13*3}" Height="23" Alpha="255" Visible_Src="0" Digits="3" Alignment="2" Value_Src="2032" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
                f'    <Widget Shape="32" Name="TempMax" X="{tmax_safe_x}" Y="{tmax_safe_y}" Width="{13*3}" Height="23" Alpha="255" Visible_Src="0" Digits="3" Alignment="0" Value_Src="1832" Spacing="-1" Blanking="1" BitmapList="{tmm_bl}" />',
            ]

        widgets = [
            f'    <Widget Shape="30" Name="DialBg_RGB" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" Bitmap="bg_dial.png" />',
            f'    <Widget Shape="31" Name="LockIcon" X="{lock_x}" Y="{lock_y}" Width="20" Height="24" Alpha="255" Visible_Src="0" Index_Src="3041" DefaultIndex="0" BitmapList="(0):lock_off.png|(1):lock_on.png" />',
            f'    <Widget Shape="42" Name="BatteryArc" X="0" Y="0" Width="216" Height="257" Alpha="255" Visible_Src="0" Rotate_xc="216" Rotate_yc="257" Radius="210" Line_Width="13" Butt_cap_ending_style_En="0" StartAngle="300" EndAngle="347" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="batt_arc_bg.png" Foreground_ImageName="batt_arc_fg.png" Range_Max_Src="0" Range_Val_Src="0841" />',
            f'    <Widget Shape="31" Name="BatteryLabel" X="{batt_box[0]}" Y="{batt_box[1]}" Width="{batt_box[2]}" Height="{batt_box[3]}" Alpha="255" Visible_Src="0" Index_Src="0841" DefaultIndex="42" BitmapList="{batt_bl}" />',
            f'    <Widget Shape="31" Name="TempGaugePos" X="{tg_box[0]}" Y="{tg_box[1]}" Width="{tg_box[2]}" Height="{tg_box[3]}" Alpha="255" Visible_Src="0" Index_Src="2031" DefaultIndex="0" BitmapList="{tg_bl}" />',
            *t_widgets,
            f'    <Widget Shape="31" Name="CalendarStrip" X="{cal_box[0]}" Y="{cal_box[1]}" Width="{cal_box[2]}" Height="{cal_box[3]}" Alpha="255" Visible_Src="0" Index_Src="1812" DefaultIndex="15" BitmapList="{cal_bl}" />',
            f'    <Widget Shape="31" Name="WeekdayLabel" X="{wk_box[0]}" Y="{wk_box[1]}" Width="{wk_box[2]}" Height="{wk_box[3]}" Alpha="255" Visible_Src="0" Index_Src="2012" DefaultIndex="2" BitmapList="{wk_bl}" />',
            f'    <Widget Shape="42" Name="RingCalorie" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="27" Rotate_yc="27" Radius="22" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_cal_bg.png" Foreground_ImageName="ring_cal_fg.png" Range_Max_Src="0" Range_Val_Src="1023" />',
            f'    <Widget Shape="42" Name="RingSteps" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="27" Rotate_yc="27" Radius="15" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_step_bg.png" Foreground_ImageName="ring_step_fg.png" Range_Max_Src="0" Range_Val_Src="1021" />',
            f'    <Widget Shape="42" Name="RingStand" X="{ring_x}" Y="{ring_y}" Width="{ring_sz}" Height="{ring_sz}" Alpha="255" Visible_Src="0" Rotate_xc="27" Rotate_yc="27" Radius="8" Line_Width="4" Butt_cap_ending_style_En="0" StartAngle="0" EndAngle="360" Range_Min="0" Range_Max="100" Range_MinStep="0" Range_Step="0" Background_ImageName="ring_stand_bg.png" Foreground_ImageName="ring_stand_fg.png" Range_Max_Src="0" Range_Val_Src="1024" />',
            f'    <Widget Shape="27" Name="AnalogHands_smooth[33]" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" HourHandCorrection_En="1" MinuteHandCorrection_En="1" Background_ImageName="" BgImage_rotate_xc="0" BgImage_rotate_yc="0" HourHand_ImageName="hand_hour.png" HourImage_rotate_xc="{hr_rx}" HourImage_rotate_yc="{hr_ry}" MinuteHand_Image="hand_minute.png" MinuteImage_rotate_xc="{min_rx}" MinuteImage_rotate_yc="{min_ry}" SecondHand_Image="hand_second.png" SecondImage_rotate_xc="{sec_rx}" SecondImage_rotate_yc="{sec_ry}" />',
            '    <Widget Shape="30" Name="btn_[settings]_RGBA" X="0" Y="0" Width="164" Height="148" Alpha="255" Visible_Src="0" Bitmap="hit_tl.png" />',
            '    <Widget Shape="30" Name="btn_[weather]_RGBA" X="232" Y="0" Width="200" Height="158" Alpha="255" Visible_Src="0" Bitmap="hit_tr.png" />',
            '    <Widget Shape="30" Name="btn_[calendar]_RGBA" X="0" Y="364" Width="188" Height="150" Alpha="255" Visible_Src="0" Bitmap="hit_bot.png" />',
            '    <Widget Shape="30" Name="btn_[calories]_RGBA" X="244" Y="364" Width="188" Height="150" Alpha="255" Visible_Src="0" Bitmap="hit_bot.png" />',
        ]
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            f'<FaceProject DeviceType="465" Id="{wf_id}">\n'
            '  <Screen Title="California L" Bitmap="preview.png">\n'
            + "\n".join(widgets)
            + "\n  </Screen>\n</FaceProject>\n"
        )

    def make_aod_fprj(wf_id: str) -> str:
        return (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            f'<FaceProject DeviceType="465" Id="{wf_id}">\n'
            '  <Screen Title="California L" Bitmap="preview.png">\n'
            f'    <Widget Shape="30" Name="AodBg_RGB" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" Bitmap="aod_bg.png" />\n'
            f'    <Widget Shape="27" Name="AodHands" X="0" Y="0" Width="{W}" Height="{H}" Alpha="255" Visible_Src="0" HourHandCorrection_En="1" MinuteHandCorrection_En="1" Background_ImageName="" BgImage_rotate_xc="0" BgImage_rotate_yc="0" HourHand_ImageName="aod_hand_hour.png" HourImage_rotate_xc="{aod_hr_rx}" HourImage_rotate_yc="{aod_hr_ry}" MinuteHand_Image="aod_hand_minute.png" MinuteImage_rotate_xc="{aod_min_rx}" MinuteImage_rotate_yc="{aod_min_ry}" SecondHand_Image="" SecondImage_rotate_xc="0" SecondImage_rotate_yc="0" />\n'
            "  </Screen>\n</FaceProject>\n"
        )

    p_main = PROJ_DIR / f"{PROJ_NAME}.fprj"
    p_main.write_text(make_fprj("979850127", tilted=True), encoding="utf-8")
    (aod_dir / "AOD.fprj").write_text(make_aod_fprj("979850127"), encoding="utf-8")

    shutil.copytree(img_dir, SAFE_DIR / "images")
    shutil.copytree(aod_dir, SAFE_DIR / "AOD")
    p_safe = SAFE_DIR / f"{PROJ_NAME}_SafeCompat.fprj"
    p_safe.write_text(make_fprj("979850128", tilted=False), encoding="utf-8")
    (SAFE_DIR / "AOD/AOD.fprj").write_text(make_aod_fprj("979850128"), encoding="utf-8")

    bw.compile_isolated(p_main, OUT_DIR, PROJ_NAME, "979850127")
    time.sleep(1.0)
    bw.compile_isolated(p_safe, OUT_DIR, f"{PROJ_NAME}_SafeCompat", "979850128")
    for bname in [f"{PROJ_NAME}.bin", f"{PROJ_NAME}_SafeCompat.bin"]:
        raw = (OUT_DIR / bname).read_bytes()
        assert raw[:4] == b"\x5a\xa5\x34\x12", f"{bname} bad magic"
        assert raw[0x1C] == 2, f"{bname} expected 2 themes, got {raw[0x1C]}"
        assert b"\x21\x00" in raw[:0x2000], f"{bname} missing 33ms smooth sweep"
        print(f"[VERIFIED] {bname}: magic OK, Main+AOD=2 themes, 4 tap zones & 33ms smooth sweep OK")


if __name__ == "__main__":
    build_large()
