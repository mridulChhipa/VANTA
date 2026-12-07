from collections import Counter

from vanta_demo.core.observation import Element
from vanta_demo.core.redact import MASK, redact_elements, redact_text

SECRETS = {
    "api_key": "gsk_abcdefghijklmnop123456",
    "email": "someone@example.com",
    "card": "4111 1111 1111 1111",
    "phone": "+91 98765 43210",
    "pan": "ABCDE1234F",
    "aadhaar": "2345 6789 0124",  # Verhoeff-valid test number, not a real person's
}


def test_each_secret_is_masked_and_counted():
    for kind, secret in SECRETS.items():
        c = Counter()
        out = redact_text(f"before {secret} after", c)
        assert secret not in out, kind
        assert MASK in out and c[kind] == 1, (kind, out, c)


def test_otp_keeps_label_masks_digits():
    c = Counter()
    assert redact_text("Your OTP: 482913", c) == f"Your OTP: {MASK}" and c["otp"] == 1


def test_non_secrets_untouched():
    for s in ["Volume 50%", "Seek 1:23 / 3:45", "Version 158.0.8127.333", "4111 1111 1111 1112"]:
        assert redact_text(s) == s


def test_password_field_value_masked():
    c = Counter()
    els = [Element(ref="e1", role="edit", name="Password", value="hunter2", states=["password"])]
    redact_elements(els, c)
    assert els[0].value == MASK and c["password_field"] == 1
