"""Product copy, palette, channels, and assistant field whitelist."""

from typing import Any

PRODUCT: dict[str, Any] = {
    "name": "Rights Ledger",
    "version": "0.1.10",
    "scope": "local",
    "slug": "rights-ledger",
    "pkg": "rights_ledger",
    "cn": "权利台账",
    "kicker": "发布前把素材权利核到证据",
    "headline": "这张图能不能投这个渠道，证据在哪。",
    "deck": "把素材、授权原件、期限、渠道和署名放进同一本档案夹。发布计划逐格核对，模糊条款留给人确认。",
    "action": "打开本次发布计划",
    "steps": [
        "登记素材与授权原件",
        "选择本次发布渠道",
        "逐格核验并导出证据包",
    ],
    "channels": [
        {"name": "web", "label": "官网", "hint": "官网首屏、落地页、下载页"},
        {"name": "social", "label": "社交媒体", "hint": "公众号、小红书、视频号"},
        {"name": "print", "label": "印刷物料", "hint": "海报、票根、包装随附"},
        {"name": "email", "label": "邮件", "hint": "EDM、客户通讯"},
    ],
    "asset_kinds": ["图片", "视频", "字体", "音乐", "图标", "插画"],
    "thumb_choices": [
        {"value": "assets/cover-mist.svg", "label": "雾港主视觉"},
        {"value": "assets/cover-flight.svg", "label": "夜航预告"},
        {"value": "assets/cover-type.svg", "label": "山海标题字"},
        {"value": "assets/cover-tide.svg", "label": "潮声环境音"},
        {"value": "assets/cover-ticket.svg", "label": "旧版票根"},
        {"value": "assets/cover-icons.svg", "label": "社媒图标组"},
        {"value": "assets/cover-blank.svg", "label": "空白档案"},
    ],
    "ai_fields": [
        {"name": "name", "label": "素材名称"},
        {"name": "kind", "label": "素材类型"},
        {"name": "source_note", "label": "来源与作者"},
        {"name": "evidence_title", "label": "授权文件名称"},
        {"name": "document_version", "label": "文件版本"},
        {"name": "page", "label": "页码"},
        {"name": "quote", "label": "原文摘录"},
        {"name": "expiry", "label": "授权截止日"},
        {"name": "channels", "label": "授权渠道（逗号分隔）"},
        {"name": "credit", "label": "署名要求"},
        {"name": "territory", "label": "地域"},
        {"name": "restrictions", "label": "使用限制"},
        {"name": "ambiguity_note", "label": "模糊条款说明"},
    ],
    "sample_text": (
        "授权确认函 · 文件版本 2026-03-12 / v1 · 第 2 页\n"
        "授权方：雾港摄影工作室（虚构）\n"
        "被授权方：夜航文化传播（虚构）\n"
        "授权素材：摄影作品《雾港主视觉》\n"
        "授权渠道：官网、社交媒体、印刷物料\n"
        "授权期限：自 2026-03-12 起至 2027-12-31 止\n"
        "署名要求：摄影 阿岚\n"
        "使用限制：不得裁切人物面部；印刷分辨率不低于 300dpi。\n"
    ),
    "theme": {
        "bg": "#e9ded1",
        "surface": "#fbf5e9",
        "surface2": "#f4e9da",
        "ink": "#2b1b18",
        "muted": "#755b53",
        "line": "#d7c2b2",
        "accent": "#7c1f2f",
        "accent2": "#315b49",
        "gold": "#b28647",
        "radius": "3px",
        "font": "Aptos, 'Segoe UI', system-ui, sans-serif",
        "serif": "'Iowan Old Style', 'Palatino Linotype', Georgia, 'Noto Serif SC', serif",
    },
    "layout": "matrix",
}
