"""The words of the order payment page ("Review and pay") in the ten languages, merged into ui_text's catalogue.

Order: pay_go, pay_title, pay_lede, pay_summary_sub, pay_with_sub, pay_redirect.
"""
from __future__ import annotations

KEYS = ("pay_go", "pay_title", "pay_lede", "pay_summary_sub", "pay_with_sub", "pay_redirect")
TEXT = {
    "en": (
        "Proceed to checkout",
        "Review and pay",
        "Confirm your order, choose a payment method and pay.",
        "Check the details of your order.",
        "Choose a payment method to continue.",
        "You'll be redirected to Paystack to complete your payment.",
    ),
    "es": (
        "Ir al pago",
        "Revisar y pagar",
        "Confirma tu pedido para empezar.",
        "Revisa los detalles de tu pedido.",
        "Elige un método de pago para continuar.",
        "Te redirigiremos a Paystack para completar el pago.",
    ),
    "zh": (
        "前往结账",
        "核对并付款",
        "确认订单即可开始。",
        "请核对订单详情。",
        "请选择付款方式以继续。",
        "您将被转到 Paystack 完成付款。",
    ),
    "ar": (
        "المتابعة إلى الدفع",
        "المراجعة والدفع",
        "أكّد طلبك للبدء.",
        "راجع تفاصيل طلبك.",
        "اختر طريقة الدفع للمتابعة.",
        "ستتم إعادة توجيهك إلى Paystack لإتمام الدفع.",
    ),
    "fr": (
        "Passer au paiement",
        "Vérifier et payer",
        "Confirmez votre commande pour commencer.",
        "Vérifiez les détails de votre commande.",
        "Choisissez un moyen de paiement pour continuer.",
        "Vous serez redirigé vers Paystack pour finaliser votre paiement.",
    ),
    "pt": (
        "Ir para o pagamento",
        "Revisar e pagar",
        "Confirme o seu pedido para começar.",
        "Confira os detalhes do seu pedido.",
        "Escolha uma forma de pagamento para continuar.",
        "Você será redirecionado ao Paystack para concluir o pagamento.",
    ),
    "de": (
        "Zur Kasse",
        "Prüfen und bezahlen",
        "Bestätigen Sie Ihren Auftrag, um zu starten.",
        "Prüfen Sie die Details Ihres Auftrags.",
        "Wählen Sie eine Zahlungsmethode, um fortzufahren.",
        "Sie werden zu Paystack weitergeleitet, um die Zahlung abzuschließen.",
    ),
    "hi": (
        "चेकआउट पर जाएँ",
        "समीक्षा करें और भुगतान करें",
        "शुरू करने के लिए अपने ऑर्डर की पुष्टि करें।",
        "अपने ऑर्डर का विवरण जाँचें।",
        "जारी रखने के लिए भुगतान का तरीका चुनें।",
        "भुगतान पूरा करने के लिए आपको Paystack पर भेजा जाएगा।",
    ),
    "ja": (
        "チェックアウトへ進む",
        "確認してお支払い",
        "ご注文を確定して開始しましょう。",
        "ご注文内容をご確認ください。",
        "続行するお支払い方法を選んでください。",
        "お支払いを完了するため、Paystackに移動します。",
    ),
    "ko": (
        "결제 진행",
        "확인 및 결제",
        "주문을 확인하면 시작됩니다.",
        "주문 내용을 확인하세요.",
        "계속하려면 결제 수단을 선택하세요.",
        "결제를 완료하기 위해 Paystack으로 이동합니다.",
    ),
    "sw": (
        "Endelea kulipa",
        "Kagua na ulipe",
        "Thibitisha oda yako ili kuanza.",
        "Kagua maelezo ya oda yako.",
        "Chagua njia ya kulipa ili kuendelea.",
        "Utaelekezwa kwenye Paystack ili kukamilisha malipo.",
    ),
}

from .ui_text_live import KEYS as _LIVE_KEYS, TEXT as _LIVE_TEXT  # noqa: E402  the order progress panel's words ride along
KEYS = KEYS + _LIVE_KEYS
TEXT = {lang: words + _LIVE_TEXT[lang] for lang, words in TEXT.items()}

from .ui_text_plan import KEYS as _PLAN_KEYS, TEXT as _PLAN_TEXT  # noqa: E402  the menu's plan card rides along too
KEYS = KEYS + _PLAN_KEYS
TEXT = {lang: words + _PLAN_TEXT[lang] for lang, words in TEXT.items()}
