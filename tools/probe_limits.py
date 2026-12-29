"""Call each configured model once and print its real limits, cost and quality.

Usage: uv run python -m tools.probe_limits
"""

import difflib
import io
import unicodedata

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ris.config import Settings
from ris.llm import ImageInput, LLMClient, LLMUnavailable
from ris.schema import ResumeFields, extraction_schema

LEFT = """LIÊN HỆ
0912 345 678
duong.nguyen@example.com
Quận Bình Thạnh, TP. HCM

KỸ NĂNG
Python, FastAPI
PostgreSQL, Redis
Giải quyết vấn đề
Tiếng Anh: TOEIC 785"""

RIGHT = """NGUYỄN THỊ THÙY DƯƠNG
Kỹ sư phần mềm

KINH NGHIỆM LÀM VIỆC
Công ty Cổ phần Phần mềm Ánh Dương
Lập trình viên Backend, 03/2021 - Hiện tại
Xây dựng hệ thống quản lý đơn hàng phục vụ
hơn 20.000 người dùng mỗi ngày.

HỌC VẤN
Trường Đại học Bách khoa Đà Nẵng
Cử nhân Khoa học Máy tính, 2016 - 2020
Điểm trung bình: 3,42/4,0"""

TRANSCRIBE = (
    "You transcribe scanned resumes. Copy every word exactly as printed, in the original "
    "language, with all accents. Finish the left column before the right column. "
    "Output only the text."
)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def page(degraded: bool) -> bytes:
    image = Image.new("RGB", (1240, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 60), LEFT, "black", ImageFont.truetype(FONT, 22), spacing=12)
    draw.text((480, 60), RIGHT, "black", ImageFont.truetype(FONT, 24), spacing=12)
    if degraded:
        image = image.rotate(1.5, expand=True, fillcolor="#ddd", resample=Image.Resampling.BICUBIC)
        image = image.filter(ImageFilter.GaussianBlur(1.3))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=60 if degraded else 90)
    return buffer.getvalue()


def words(text: str) -> list[str]:
    return unicodedata.normalize("NFC", text).split()


def show(name: str, client: LLMClient, result) -> None:
    print(f"\n== {name}")
    print(f"cost ${result.cost_usd:.5f}, {result.latency_s:.1f}s")
    for header, value in sorted(client.last_headers.items()):
        if "ratelimit" in header:
            print(f"  {header}: {value}")


def main() -> None:
    load_dotenv()
    settings = Settings.load()
    client = LLMClient(settings, "live")
    print(f"provider: {settings.provider}, models: {settings.models}")

    expected = words(LEFT + "\n" + RIGHT)
    for degraded in (False, True):
        name = f"vision, {'tilted and blurred' if degraded else 'clean'}"
        try:
            image = ImageInput(page(degraded), f"probe:{degraded}")
            result = client.complete("vision", TRANSCRIBE, "Transcribe this page.", [image])
        except LLMUnavailable as error:
            print(f"\n== {name}\nFAILED: {error}")
            continue
        show(name, client, result)
        got = words(result.text)
        matcher = difflib.SequenceMatcher(None, expected, got, autojunk=False)
        matched = sum(block.size for block in matcher.get_matching_blocks())
        print(f"words read correctly and in order: {matched}/{len(expected)}")
        for tag, a1, a2, b1, b2 in matcher.get_opcodes():
            if tag != "equal":
                print(f"  expected {expected[a1:a2]} got {got[b1:b2]}")

    for role in ("text", "judge"):
        try:
            result = client.complete(
                role,
                "Extract the resume into the schema. Use null for anything not stated.",
                LEFT + "\n\n" + RIGHT,
                schema=extraction_schema(),
            )
        except LLMUnavailable as error:
            print(f"\n== {role}, nested schema\nFAILED: {error}")
            continue
        show(f"{role}, nested schema", client, result)
        fields = ResumeFields.model_validate(result.data)
        print(fields.model_dump_json(indent=1))


if __name__ == "__main__":
    main()
