"""财报原件 (巨潮资讯): 标题解析 / PDF 直链推导 / 下载缓存.

原件来源: 巨潮资讯 (官方披露平台), 经 akshare stock_zh_a_disclosure_report_cninfo
查询年报/半年报/一季报/三季报公告; PDF 直链由公告详情链接推导 (static.cninfo.com.cn).
PDF 不入 .db (避免库膨胀), 缓存于 data/reports/{code}/; 元数据随 .db 迁移,
换机后按 pdf_url 重新下载即可.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import requests

# 内部类型 → 巨潮公告分类
REPORT_TYPES = {"annual": "年报", "interim": "半年报", "q1": "一季报", "q3": "三季报"}
REPORT_TYPE_LABELS = {"annual": "年报", "interim": "半年报", "q1": "一季报", "q3": "三季报"}
_TYPE_PERIOD_MD = {"annual": "12-31", "interim": "06-30", "q1": "03-31", "q3": "09-30"}
# 非完整原件: 摘要/英文版/已取消公告
_EXCLUDE_KEYWORDS = ("摘要", "英文", "已取消")


def parse_filing_period(title: str, report_type: str) -> str | None:
    """公告标题 → 报告期: '…2023年度报告' → 2023-12-31; 无法解析年份返回 None."""
    m = re.search(r"(20\d{2})\s*年", title)
    if m is None or report_type not in _TYPE_PERIOD_MD:
        return None
    return f"{m.group(1)}-{_TYPE_PERIOD_MD[report_type]}"


def is_full_report(title: str) -> bool:
    """过滤摘要/英文版/已取消, 只留完整原件."""
    return not any(k in title for k in _EXCLUDE_KEYWORDS)


def pdf_url_from_detail(detail_url: str) -> tuple[str, str]:
    """公告详情链接 → (announcement_id, PDF 直链).

    详情链接含 announcementId 与 announcementTime (日期字符串或毫秒时间戳),
    直链格式: http://static.cninfo.com.cn/finalpage/{YYYY-MM-DD}/{id}.PDF
    """
    q = parse_qs(urlparse(detail_url).query)
    aid = q["announcementId"][0]
    ts = q["announcementTime"][0]
    if ts.isdigit() and len(ts) >= 13:  # 毫秒时间戳
        day = pd.Timestamp(int(ts), unit="ms").strftime("%Y-%m-%d")
    else:
        day = ts[:10]
    return aid, f"http://static.cninfo.com.cn/finalpage/{day}/{aid}.PDF"


def cache_path(data_dir: Path, code: str, period: str, report_type: str) -> Path:
    """PDF 本地缓存路径 (相对 data_dir 存储, 随目录可拷贝)."""
    return data_dir / "reports" / code / f"{period}_{report_type}.pdf"


def download_pdf(url: str, dest: Path, timeout: int = 120) -> int:
    """流式下载 PDF 到 dest (先写临时文件再原子改名), 返回字节数.

    校验响应为 PDF (拒绝 HTML 错误页); 失败抛异常, 不留半成品文件.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".pdf.part")
    size = 0
    try:
        with requests.get(url, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            ctype = r.headers.get("Content-Type", "")
            if "pdf" not in ctype and "octet-stream" not in ctype:
                raise ValueError(f"响应不是 PDF (Content-Type={ctype}), 链接可能已失效")
            with tmp.open("wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 16):
                    f.write(chunk)
                    size += len(chunk)
        if size == 0:
            raise ValueError("下载内容为空")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return size