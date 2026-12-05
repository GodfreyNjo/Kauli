"""The menu's plan card and upgrade button, and the Upload & Process card's hint, in the eleven languages.

Order: plan_left, plan_upgrade, plan_free, act_upload_s. Merged into ui_text's catalogue through ui_text_pay.
"""
from __future__ import annotations

KEYS = ('plan_left', 'plan_upgrade', 'plan_free', 'act_upload_s')
TEXT = {
    "en": ('{n} of {total} min left', 'Upgrade to {plan}', 'Free', 'Transcribe / translate'),
    "es": ('Quedan {n} de {total} min', 'Mejorar a {plan}', 'Gratis', 'Transcribir / traducir'),
    "fr": ('{n} min sur {total} restantes', 'Passer à {plan}', 'Gratuit', 'Transcrire / traduire'),
    "pt": ('Restam {n} de {total} min', 'Mudar para {plan}', 'Grátis', 'Transcrever / traduzir'),
    "de": ('Noch {n} von {total} Min.', 'Upgrade auf {plan}', 'Kostenlos', 'Transkribieren / übersetzen'),
    "zh": ('剩余 {n}/{total} 分钟', '升级到 {plan}', '免费', '转写 / 翻译'),
    "ar": ('متبقٍ {n} من {total} دقيقة', 'الترقية إلى {plan}', 'مجاني', 'تفريغ / ترجمة'),
    "hi": ('{total} में से {n} मिनट बचे', '{plan} पर अपग्रेड करें', 'मुफ़्त', 'ट्रांसक्राइब / अनुवाद'),
    "ja": ('残り {n}/{total} 分', '{plan} にアップグレード', '無料', '文字起こし / 翻訳'),
    "ko": ('{total}분 중 {n}분 남음', '{plan}(으)로 업그레이드', '무료', '받아쓰기 / 번역'),
    "sw": ('Dakika {n} kati ya {total} zimebaki', 'Panda hadi {plan}', 'Bure', 'Nukuu / tafsiri'),
}
