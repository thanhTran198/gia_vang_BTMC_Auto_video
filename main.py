from curl_cffi import requests, CurlMime
from fake_useragent import UserAgent
from bs4 import BeautifulSoup
import re
from datetime import datetime, timezone, timedelta
import sys
import os
import requests as fb_requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import asyncio
import edge_tts
import subprocess
import json
import textwrap
import time
import random

# ====== CẤU HÌNH ======
URL = "https://btmc.vn/"
VN_TZ = timezone(timedelta(hours=7))

background_video = "anh.png"
output_video = "final.mp4"
audio_file = "voice.mp3"
text_file = "text.txt"
link_cmt_video = "Tín đồ của vàng thì không thể thiếu thứ này: https://s.shopee.vn/805ImivEO0 \n Sản phẩm shopee Sale 1k hôm nay: https://s.shopee.vn/BMR9kO1sv"


SHOPEE_1 = "https://s.shopee.vn/805ImivEO0"
SHOPEE_2 = "https://s.shopee.vn/BMR9kO1sv"

PAGE_ID = "727393587127578"
TOKEN = "EAAKFCBBvO9gBS1ZATSH0vN2bZAc0muY9hWFa7K7xRCEriJrWS6ZCWyveqyl3a1UGwVfdcUwnrcErNEYXJsBookrPNzLuxyf40bUqHKvpA4F7CgmZCGeOyVnnRsUvsAkYjulXjHCQVbTdxnHBUUTCVl52kJLF7qtRMCYUkLZClwxknww14OW6VKPxWZCsxbALf21gRXJZC0ZCdt73wLa8hTAE"

INPUT_FILE = "vang.jpg"
OUTPUT_DIR = "output_crops"
WIDTH, HEIGHT = 1200, 630
IMAGE_NAME = "gold_btmc_today.png"
# FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_PATH = r"C:\Windows\Fonts\arialbd.ttf"

os.makedirs(OUTPUT_DIR, exist_ok=True)
ua = UserAgent()

def notify_telegram(msg):
    BOT_TOKEN = "8444061833:AAF4hDbZsSxVfzejqdm3QLhBMkxSi0UvtJs"
    CHAT_ID = "6201614711"

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": msg
        },
        timeout=10
    )

def check_fb_token_and_notify():
    APP_ID = os.getenv("709219635379160")
    APP_SECRET = os.getenv("0365296c1c7613b9a32af0e87bdd9dc2")
    PAGE_TOKEN = os.getenv(TOKEN)

    if not APP_ID or not APP_SECRET or not PAGE_TOKEN:
        return  # thiếu config thì bỏ qua

    app_token = f"{APP_ID}|{APP_SECRET}"
    url = "https://graph.facebook.com/debug_token"

    r = requests.get(url, params={
        "input_token": PAGE_TOKEN,
        "access_token": app_token
    }, timeout=10)

    data = r.json()
    if not data.get("data", {}).get("is_valid", False):
        notify_telegram("❌ TOKEN FACEBOOK KHÔNG HỢP LỆ / ĐÃ HẾT HẠN")
        raise Exception("FB token invalid")

    expires_at = data["data"].get("expires_at")
    if expires_at:
        expire_time = datetime.fromtimestamp(expires_at)
        now = datetime.utcnow()
        days_left = (expire_time - now).days
        if days_left <= 3:
            notify_telegram(
                f"⚠️ TOKEN FACEBOOK SẮP HẾT HẠN ({days_left} ngày)\nHạn: {expire_time}"
            )


def is_price(x):
    return re.fullmatch(r"[\d.,]+|Liên hệ", x or "") is not None


def chuan_hoa_gia_theo_loai(gia_str, la_vang=True):
    """Tự động chuẩn hóa giá đầy đủ chữ số cho Vàng (*1000) và Bạc (*100)"""
    if not gia_str or "Liên hệ" in gia_str:
        return "Liên hệ"
    try:
        so_sach = float(gia_str.replace(".", "").replace(",", ".").strip())
        if la_vang:
            gia_VND = int(so_sach * 1000)
        else:
            gia_VND = int(so_sach * 1000)
        return f"{gia_VND:,}".replace(",", ".")
    except Exception:
        return gia_str


def crawl_btmc(max_retries=3):
    attempt = 0

    while attempt < max_retries:
        try:
            print(f"🔄 Đang thử lần {attempt + 1}...")

            r = requests.get(
                URL,
                impersonate=random.choice(
                    ["chrome", "chrome131", "chrome136", "edge101"]
                ),
                headers={
                    "User-Agent": ua.random,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                timeout=120,
            )
            print(r.status_code)
            print(r.text[:500])

            if r.status_code != 200:
                raise Exception(f"Status code: {r.status_code}")

            soup = BeautifulSoup(r.text, "html.parser")
            rows = soup.select("table tr")
            lines = []

            for row in rows:
                cols = [
                    " ".join(c.stripped_strings)
                    for c in row.select("td")
                    if c.get_text(strip=True)
                ]

                if not cols:
                    continue

                # === KIỂM TRA ĐIỀU KIỆN DỪNG: CẮT BỎ TỪ BẠC THỎI VRTL Ag TRỞ XUỐNG ===
                # Nếu phát hiện thấy cụm từ khóa này ở cột tên, vòng lặp sẽ dừng ngay lập tức
                if "BẠC THỎI BẠC RỒNG THĂNG LONG" in cols[0].upper():
                    print(
                        f"🛑 Đã chạm điểm dừng chặn: {cols[0]}. Bỏ qua toàn bộ dòng phía dưới."
                    )
                    break

                if len(cols) == 4 and is_price(cols[2]) and is_price(cols[3]):
                    ten, loai, mua, ban = cols

                    ten = (
                        ten.replace("999.9 (24k)", "")
                        .replace("99.9 (24k)", "")
                        .strip()
                    )
                    loai = (
                        loai.replace("999.9 (24k)", "")
                        .replace("99.9 (24k)", "")
                        .strip()
                    )

                    la_vang = "BẠC" not in ten.upper()
                    mua_full = chuan_hoa_gia_theo_loai(mua, la_vang=la_vang)
                    ban_full = chuan_hoa_gia_theo_loai(ban, la_vang=la_vang)

                    if loai:
                        lines.append(
                            f"{ten} | {loai} | Mua: {mua_full} | Bán: {ban_full}"
                        )
                    else:
                        lines.append(
                            f"{ten} | Mua: {mua_full} | Bán: {ban_full}"
                        )

                elif len(cols) == 3 and is_price(cols[1]) and is_price(cols[2]):
                    ten, mua, ban = cols

                    ten = (
                        ten.replace("999.9 (24k)", "")
                        .replace("99.9 (24k)", "")
                        .strip()
                    )

                    la_vang = "BẠC" not in ten.upper()
                    mua_full = chuan_hoa_gia_theo_loai(mua, la_vang=la_vang)
                    ban_full = chuan_hoa_gia_theo_loai(ban, la_vang=la_vang)
                    lines.append(f"{ten} | Mua: {mua_full} | Bán: {ban_full}")

            if not lines:
                raise Exception("Không lấy được dữ liệu giá")

            # ===== GHI FILE (Ngang hàng main.py) =====
            current_dir = os.path.dirname(os.path.abspath(__file__))
            file_path = os.path.join(current_dir, "gia_goc.txt")

            with open(file_path, "w", encoding="utf-8") as f:
                for line in lines:
                    f.write(line + "\n")

            print(f"✅ Lấy giá thành công và lưu tại: {file_path}")
            return lines

        except Exception as e:
            print(f"❌ Lỗi lần {attempt + 1}: {e}")
            attempt += 1

            if attempt < max_retries:
                print("⏳ Chờ 5 giây rồi thử lại...")
                time.sleep(5)
            else:
                print("🚫 Thử 3 lần thất bại")
                return None


def format_text(lines):
    out = []
    inserted = False

    for line in lines:
        if "VÀNG" in line:
            out.append("📀 " + line)
            # if not inserted:
            #     out.append(f"👉Sổ đựng vàng nhẫn: {SHOPEE_1}")
            #     out.append(f"👉Sản phẩm sale hôm nay: {SHOPEE_2}")
            #     inserted = True
        elif "BẠC" in line:
            out.append("💿 " + line)
        else:
            out.append(line)

    return "\n".join(out)


def create_image():
    # today = datetime.now().strftime("%d/%m/%Y %H:%M")
    today = datetime.now(VN_TZ).strftime("%d/%m/%Y %H:%M")

    # ===== 1. CROP NGẪU NHIÊN =====
    with Image.open(INPUT_FILE) as img:
        img_width, img_height = img.size
        left = random.randint(0, img_width - WIDTH)
        top = random.randint(0, img_height - HEIGHT)
        cropped = img.crop((left, top, left + WIDTH, top + HEIGHT))

    # ===== 2. BIẾN ĐỔI MÀU NHẸ =====
    cropped = ImageEnhance.Brightness(cropped).enhance(random.uniform(0.95, 1.05))
    cropped = ImageEnhance.Contrast(cropped).enhance(random.uniform(0.95, 1.05))

    draw = ImageDraw.Draw(cropped)

    title = "GIÁ VÀNG BẢO TÍN MINH CHÂU\nHÔM NAY"

    if not os.path.exists(FONT_PATH):
        raise Exception("Không tìm thấy font")

    # ===== 3. CHỌN FONT_SIZE PHÙ HỢP =====
    font_size = 300
    while font_size > 20:
        font_title = ImageFont.truetype(FONT_PATH, font_size)
        bbox = draw.multiline_textbbox((0, 0), title, font=font_title, spacing=20)
        w, h = bbox[2]-bbox[0], bbox[3]-bbox[1]
        # Phải vừa trong 90% chiều rộng và 60% chiều cao
        if w <= WIDTH * 0.9 and h <= HEIGHT * 0.6:
            break
        font_size -= 5

    font_date = ImageFont.truetype(FONT_PATH, int(font_size * 0.45))

    # ===== 4. VỊ TRÍ CHỮ =====
    # Giới hạn offset nhỏ để chữ không tràn
    max_offset_x = int((WIDTH - w) * 0.05)
    max_offset_y = int((HEIGHT - h) * 0.05)
    offset_x = random.randint(-max_offset_x, max_offset_x)
    offset_y = random.randint(-max_offset_y, max_offset_y)

    # ===== 5. VẼ CHỮ =====
    text_color = (255, 255, 255)  # trắng
    stroke_color = (0, 0, 0)      # viền đen
    stroke_width = 3

    draw.multiline_text(
        ((WIDTH - w) / 2 + offset_x, (HEIGHT - h) / 2 - 60 + offset_y),
        title,
        fill=text_color,
        font=font_title,
        align="center",
        spacing=20,
        stroke_width=stroke_width,
        stroke_fill=stroke_color
    )

    # Vẽ ngày
    dw = draw.textbbox((0, 0), today, font=font_date)[2]
    draw.text(
        ((WIDTH - dw) / 2 + offset_x, (HEIGHT + h) / 2 - 20 + offset_y),
        today,
        fill=text_color,
        font=font_date,
        stroke_width=stroke_width,
        stroke_fill=stroke_color
    )

    # ===== 6. NOISE NHẸ =====
    pixels = cropped.load()
    for _ in range(300):
        x = random.randint(0, WIDTH - 1)
        y = random.randint(0, HEIGHT - 1)
        pixels[x, y] = tuple(random.randint(0, 255) for _ in range(3))

    # ===== 7. LƯU FILE =====
    output_file = os.path.join(OUTPUT_DIR, f"img_{random.randint(10000,99999)}.jpg")
    cropped.save(output_file, quality=random.randint(85, 95))
    return output_file



def create_video():
    print("đang tạo video đầy đủ nội dung......")
    today = datetime.now(VN_TZ).strftime("%d/%m/%Y")

    current_dir = os.path.dirname(os.path.abspath(__file__))
    file_goc_path = os.path.join(current_dir, "gia_goc.txt")

    if not os.path.exists(file_goc_path):
        print(f"❌ Không tìm thấy file {file_goc_path}. Dừng tiến trình video.")
        return

    with open(file_goc_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    # ==========================================
    # CẤU TRÚC CHUỖI NỘI DUNG (AUDIO VÀ VIDEO ĐỒNG BỘ)
    # ==========================================
    audio_text = f"Giá vàng hôm nay, ngày {today}. Sau đây là thông tin chi tiết: "

    video_text = f"GIÁ VÀNG HÔM NAY\nNgày: {today}\n"
    video_text += "──────────────────────────────\n\n"

    for line in lines:
        line = line.strip()
        if not line or "|" not in line:
            continue

        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 4:
            ten_goc, loai, mua_raw, ban_raw = parts
        elif len(parts) == 3:
            ten_goc, mua_raw, ban_raw = parts
        else:
            continue

        mua_so = mua_raw.replace("Mua:", "").strip()
        ban_so = ban_raw.replace("Bán:", "").strip()

        # Chỉ xử lý các sản phẩm VÀNG (Bỏ qua các dòng chứa chữ BẠC)
        if "BẠC" not in ten_goc.upper():
            # 1. Đưa vào giọng đọc AI
            audio_text += f" Loại {ten_goc}. Giá mua vào là {mua_so} đồng, giá bán ra là {ban_so} đồng; "

            # 2. Đưa vào chữ hiển thị trên màn hình video
            video_text += f"🔸 {ten_goc}\n   Mua vào: {mua_so}\n   Bán ra: {ban_so}\n\n"

    video_text += "──────────────────────────────\n"
    video_text += "✨ Nhấn Follow kênh để nhận giá vàng mỗi ngày!"

    # ==========================================
    # AUTO XUỐNG DÒNG CHUẨN (KHÔNG THÊM KHOẢNG TRẮNG)
    # ==========================================
    def wrap_text(text, width=32):
        lines = []
        for paragraph in text.split("\n"):
            paragraph = paragraph.strip()
            if not paragraph:
                lines.append("")
                continue
            wrapped = textwrap.fill(
                paragraph,
                width=width,
                break_long_words=False,
                break_on_hyphens=False,
            )
            lines.append(wrapped)
        return "\n".join(lines).replace("\r", "")

    wrapped_text = wrap_text(video_text, 32)

    # ==========================================
    # TẠO FILE AUDIO TỪ AUDIO_TEXT
    # ==========================================
    async def create_audio_retry(text_for_audio, audio_file, retry=5):
        for i in range(retry):
            try:
                communicate = edge_tts.Communicate(
                    text_for_audio, "vi-VN-HoaiMyNeural"
                )
                await communicate.save(audio_file)

                if (
                    os.path.exists(audio_file)
                    and os.path.getsize(audio_file) > 0
                ):
                    print("Tạo audio thành công")
                    return
                else:
                    raise Exception("File audio rỗng")
            except Exception as e:
                print(f"Lỗi TTS lần {i+1}: {e}")
                time.sleep(8)
        raise Exception("TTS thất bại sau nhiều lần thử")

    asyncio.run(create_audio_retry(audio_text, audio_file))

    # ==========================================
    # LẤY ĐỘ DÀI AUDIO ĐỂ ĐỒNG BỘ VIDEO
    # ==========================================
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            audio_file,
        ],
        capture_output=True,
        text=True,
    )
    audio_duration = float(json.loads(probe.stdout)["format"]["duration"])

    # ==========================================
    # GHI FILE TEXT NẰM NGANG HÀNG MAIN.PY
    # ==========================================
    text_file_path = os.path.join(current_dir, "text.txt")
    with open(text_file_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(wrapped_text.strip())

    # ==========================================
    # RENDER VIDEO CHUẨN 1080x1920 (HIỆU ỨNG CUỘN ĐỀU)
    # ==========================================
    # Thiết lập chữ cuộn từ dưới màn hình lên (y='h-t*28') để khớp với danh sách dài
    subprocess.run([
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        "anh.png",
        "-i",
        audio_file,
        "-t",
        str(audio_duration),
        "-filter_complex",
        f"[0:v]scale=1080:1920[v];"
        f"[v]drawtext="
        f"font='Arial':"
        f"textfile='{text_file_path}':"
        f"fontcolor=white:"
        f"fontsize=44:"
        f"line_spacing=15:"
        f"box=1:"
        f"boxcolor=black@0.5:"
        f"boxborderw=40:"
        f"borderw=2:"
        f"bordercolor=black:"
        f"x=(w-text_w)/2:"
        f"y='(h*0.3)-(t*28)'"  # Xuất phát tại 30% chiều cao (h*0.3), mỗi giây trôi qua cuộn lên 28px
        f"[vout]",
        "-map",
        "[vout]",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-shortest",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-movflags",
        "+faststart",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        output_video,
    ])

    print("Hoàn thành tạo video đầy đủ nội dung:", output_video)


def get_comment(link_sp, link_sale):
    hooks = [
        "🔥 Có cái này dành cho ai hay giữ vàng",
        "💥 Nay thấy deal ngon nên chia sẻ",
        "📦 Ai cần thì xem nhanh kẻo hết",
        "👀 Món này đang nhiều người mua",
        "⏰ Sale đang chạy, tranh thủ",
        "👍 Cái này dùng khá tiện, giá ổn"
    ]

    intro_links = [
        "👉 Sản phẩm:",
        "👉 Link sản phẩm:",
        "👉 Xem sản phẩm:",
    ]

    intro_sale = [
        "💥 Deal hôm nay:",
        "🔥 SP Sale hôm nay:",
        "👉 Ưu đãi HOT:",
    ]

    endings = [
        "",
        " (đang giảm)",
        " (giá tốt)",
        " (còn hàng)",
        " (nên xem sớm)"
    ]

    # random format xuống dòng hoặc cùng dòng
    sep1 = "\n" if random.random() > 0.5 else " | "
    sep2 = "\n" if random.random() > 0.5 else " | "

    comment = (
        f"{random.choice(hooks)}{sep1}"
        f"{random.choice(intro_links)} {link_sp}{random.choice(endings)}{sep2}"
        f"{random.choice(intro_sale)} {link_sale}{random.choice(endings)}"
    )

    # random viết hoa nhẹ
    if random.random() > 0.75:
        comment = comment.replace(link_sp, "<<<SP>>>").replace(link_sale, "<<<SALE>>>")
        comment = comment.upper()
        comment = comment.replace("<<<SP>>>", link_sp).replace("<<<SALE>>>", link_sale)

    return comment

def get_caption_video():
    hooks = [
        "🔥 Giá vàng hôm nay có biến động",
        "📈 Cập nhật giá vàng mới nhất",
        "👀 Sáng nay vàng có dấu hiệu lạ (xem giá ở video)",
        "⏰ Giá vàng vừa cập nhật",
        "📊 Theo dõi giá vàng mỗi ngày"
    ]

    contents = [
        "Ai đang giữ vàng nên chú ý",
        "Thị trường đang có dấu hiệu thay đổi",
        "Nhiều người đang bắt đầu quan tâm",
        "Giá đang có xu hướng nhẹ",
        "Nên theo dõi kỹ hôm nay"
    ]

    ctas = [
        "👉 Link mình để dưới comment",
        "👉 Xem chi tiết ở comment",
        "👉 Mình để link bên dưới",
        "👉 Tham khảo thêm dưới comment"
    ]

    questions = [
        "💬 Mọi người nghĩ mai tăng hay giảm?",
        "💬 Ai đang giữ vàng vào trao đổi nhé",
        "💬 Anh em dự đoán xu hướng sao?",
        "",
        ""
    ]

    caption = (
        f"{random.choice(hooks)}\n"
        f"{random.choice(contents)}\n\n"
        f"{random.choice(ctas)}\n"
        f"{random.choice(questions)}"
    )

    return caption.strip()


def post_to_facebook(message, href_image):
    print("Đang đăng bài viết lên Facebook...")

    # href_image = create_image()
    url = f"https://graph.facebook.com/v19.0/{PAGE_ID}/photos"
    with open(href_image, "rb") as img:
        files = {"source": img}
        data = {
            "caption": message,
            "access_token": TOKEN
        }
        r = fb_requests.post(url, files=files, data=data)
        print("FB:", r.status_code, r.text)
        
        # ✅ kiểm tra thành công
        if r.status_code == 200:
            result = r.json()

            if "id" in result:
                post_id = result["id"]
                print("Đăng thành công. POST ID:", post_id)
                img.close()
                if os.path.exists(href_image):
                    os.remove(href_image) # sửa
                    print("Đã xóa ảnh:", href_image)
                return post_id
            else:
                print("Lỗi: Không có ID trả về")
                return None
        else:
            print("Đăng post thất bại")
            return None
        
def post_to_video_fb(video_path, message):
    import requests

    print("Đang đăng video lên Facebook...")

    url = f"https://graph.facebook.com/v19.0/{PAGE_ID}/videos"

    try:
        url_upload = f"{url}?access_token={TOKEN}"

        with open(video_path, "rb") as f:
            files = {
                "source": ("video.mp4", f, "video/mp4")
            }

            data = {
                "description": message
            }

            r = requests.post(url_upload, files=files, data=data)

        print("FB VIDEO:", r.status_code, r.text)

        # ✅ kiểm tra thành công
        if r.status_code == 200:
            result = r.json()

            if "id" in result:
                video_id = result["id"]
                print("Đăng thành công. VIDEO ID:", video_id)

                # 🔥 XÓA FILE SAU KHI ĐĂNG OK
                if os.path.exists(video_path):
                    os.remove(video_path)
                    print("Đã xoá file video local")

                return video_id
            else:
                print("Lỗi: Không có ID trả về")
                return None
        else:
            print("Đăng video thất bại")
            return None

    except Exception as e:
        print("Lỗi khi đăng video:", e)
        return None

def comment_video(video_id, comment_text):
    comment_url = f"https://graph.facebook.com/v19.0/{video_id}/comments"

    response = requests.post(comment_url, data={
        "message": comment_text,
        "access_token": TOKEN
    })

    print("COMMENT:", response.status_code, response.text)

    if response.status_code == 200:
        result = response.json()
        if "id" in result:
            print("✅ Comment thành công. ID:", result["id"])
            return True
        else:
            print("❌ Không có ID comment trong phản hồi")
            return False
    else:
        print("❌ Comment thất bại")
        return False

# ====== MAIN ======
try:
    check_fb_token_and_notify()

    now = datetime.now(VN_TZ).strftime("%d/%m/%Y %H:%M")

    lines = crawl_btmc()

    if lines is None:
        print("❌ Không lấy được dữ liệu BTMC")
        sys.exit(1)

    now_how  = datetime.now(VN_TZ).strftime("%H") 
    # now_how = 9
    if 10 <= int(now_how) < 18:
        #time tao video
        print(True)
        create_video()
        video_id = post_to_video_fb("final.mp4",get_caption_video())
        if video_id == None:
            print("không đăng được video.")
            exit()
        comment_video(video_id, link_cmt_video)
        notify_telegram(f"✅ Video Giá vàng bảo tín minh châu đã được đăng ({now})")
        
    else:
        print("đang tạo text và hình ảnh...")
        body = format_text(lines)

        final_text = f"""GIÁ VÀNG BẢO TÍN MINH CHÂU HÔM NAY ({now})

{body}

💬 Mọi người dự đoán mai vàng tăng hay giảm?

👉 Chi tiết & đồ hỗ trợ mình để dưới comment

Tham gia nhóm cập nhật giá vàng hằng ngày:
https://www.facebook.com/share/g/1KjEDE9EKU/
""".strip()

        with open("gia.txt", "w", encoding="utf-8") as f:
            f.write(final_text)

        href_image = create_image()
        id_post = post_to_facebook(final_text, href_image)
        comment_video(id_post, get_comment("https://s.shopee.vn/805ImivEO0","https://s.shopee.vn/BMR9kO1sv"))
        print("✅ Hoàn tất")
        notify_telegram(f"✅ Giá vàng bảo tín minh châu đã được đăng ({now})")

except Exception as e:
    err = f"❌ LỖI SCRIPT GIÁ VÀNG BTMC:\n{e}"
    print(err)
    notify_telegram(err)
    sys.exit(1)
