"""Gemini AI Executive Sports Analyst, Telegram Report Dispatcher & Weekly Email Cron."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx
from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)
_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash")


def get_ai_executive_analysis(
    summary_payload: dict[str, Any],
    *,
    lang: str = "ar",
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Generate structured AI executive sports analytics insights using Gemini API."""
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_CLOUD_API_KEY") or "").strip()
    cache_key = f"hz:analytics:ai:{summary_payload.get('start_date')}:{summary_payload.get('end_date')}:{lang}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    if not api_key:
        return {"ok": False, "error": "GEMINI_API_KEY غير مضبوط في .env"}

    lang_instr = "اكتب التقرير باللغة العربية الاحترافية الواضحة." if lang == "ar" else "Write the executive report in crisp professional English."
    prompt = (
        f"You are the Chief Growth & Sports Analytics Director for Hazazi Sport (هزازي سبورت). {lang_instr}\n"
        "Analyze the JSON metrics below and return ONLY valid JSON with keys:\n"
        '{"headline": str, "executive_summary": str, "strengths": [str, ...], "alerts": [str, ...], "action_plan": [str, ...]}\n'
        f"METRICS:\n{json.dumps(summary_payload, ensure_ascii=False)[:6000]}"
    )

    last_err = ""
    for model in _MODELS:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = httpx.post(
                url,
                params={"key": api_key},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                timeout=25.0,
            )
            if resp.status_code != 200:
                last_err = f"{model} HTTP {resp.status_code}: {resp.text[:160]}"
                continue
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            result = {
                "ok": True,
                "model": model,
                "headline": parsed.get("headline", ""),
                "executive_summary": parsed.get("executive_summary", ""),
                "strengths": parsed.get("strengths", [])[:5],
                "alerts": parsed.get("alerts", [])[:5],
                "action_plan": parsed.get("action_plan", [])[:5],
                "error": "",
            }
            cache.set(cache_key, result, 60 * 60)
            return result
        except Exception as exc:
            last_err = str(exc)
            logger.warning("Gemini AI error (%s): %s", model, exc)

    return {"ok": False, "error": last_err or "تعذر توليد التحليل الذكي حالياً."}


def send_report_to_telegram(report: dict[str, Any]) -> dict[str, Any]:
    """Send AI Executive Report summary to configured Telegram Bot & Chat."""
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return {"sent": False, "error": "TELEGRAM_BOT_TOKEN أو TELEGRAM_CHAT_ID غير مضبوط في .env"}

    lines = [
        "📊 *تقرير هزازي سبورت التحليلي (AI)*",
        f"*{report.get('headline', 'ملخص الأداء')}*",
        "",
        str(report.get("executive_summary", ""))[:900],
    ]
    if actions := report.get("action_plan"):
        lines.append("\n🎯 *خطة العمل المقترحة:*")
        for idx, act in enumerate(actions[:5], start=1):
            lines.append(f"{idx}. {act}")
    text = "\n".join(lines)[:3900]

    try:
        resp = httpx.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            timeout=12.0,
        )
        if resp.status_code == 200 and resp.json().get("ok"):
            return {"sent": True, "error": ""}
        return {"sent": False, "error": f"Telegram HTTP {resp.status_code}: {resp.text[:160]}"}
    except Exception as exc:
        return {"sent": False, "error": str(exc)}


def send_weekly_executive_email(payload: dict[str, Any]) -> dict[str, Any]:
    """Dispatch weekly HTML executive summary via configured Django SMTP."""
    recipient = (os.environ.get("REPORT_RECIPIENT_EMAIL") or os.environ.get("RECIPIENT_ADDRESS") or "").strip()
    if not recipient:
        return {"sent": False, "error": "REPORT_RECIPIENT_EMAIL غير مضبوط في .env"}

    kpis = payload.get("kpis", {})
    subject = f"📊 التقرير الأسبوعي — هزازي سبورت ({payload.get('start_date')} → {payload.get('end_date')})"
    html = (
        f"<div dir='rtl' style='font-family:Arial,sans-serif;padding:20px'>"
        f"<h2>📊 التقرير التنفيذي الأسبوعي — هزازي سبورت</h2>"
        f"<p>الفترة: <strong>{payload.get('start_date')}</strong> إلى <strong>{payload.get('end_date')}</strong></p>"
        f"<ul>"
        f"<li>الزيارات البشرية: <strong>{kpis.get('visits', 0)}</strong></li>"
        f"<li>الزوار الفريدون: <strong>{kpis.get('unique_visitors', 0)}</strong></li>"
        f"<li>مشاهدات الصفحات: <strong>{kpis.get('pageviews', 0)}</strong></li>"
        f"<li>متوسط البقاء: <strong>{kpis.get('avg_stay', '0ث')}</strong></li>"
        f"</ul></div>"
    )
    msg = EmailMultiAlternatives(subject, "تقرير هزازي سبورت الأسبوعي", settings.DEFAULT_FROM_EMAIL, [recipient])
    msg.attach_alternative(html, "text/html")
    msg.send(fail_silently=False)
    return {"sent": True, "recipient": recipient}
