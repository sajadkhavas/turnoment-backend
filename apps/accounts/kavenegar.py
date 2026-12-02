"""Login OTP transport. Disabled until explicitly selected and configured."""

import contextlib
import http.client
import json
import re
from urllib.parse import urlencode

from django.conf import settings

from apps.accounts.otp import OtpDelivery, OtpDeliveryUnavailable


class KavenegarOtpSender:
    @staticmethod
    def configuration_ready() -> bool:
        return bool(
            re.fullmatch(r"[A-Za-z0-9]{16,256}", getattr(settings, "KAVENEGAR_API_KEY", ""))
            and re.fullmatch(
                r"[A-Za-z0-9_-]{1,100}", getattr(settings, "KAVENEGAR_VERIFY_TEMPLATE", "")
            )
        )

    def send(self, delivery: OtpDelivery) -> None:
        if (
            not self.configuration_ready()
            or not re.fullmatch(r"\+989[0-9]{9}", delivery.phone)
            or not re.fullmatch(r"[0-9]{6}", delivery.code)
        ):
            raise OtpDeliveryUnavailable("OTP delivery is unavailable.")
        connection = None
        failed = False
        try:
            connection = http.client.HTTPSConnection("api.kavenegar.com", timeout=5)
            connection.request(
                "POST",
                f"/v1/{settings.KAVENEGAR_API_KEY}/verify/lookup.json",
                body=urlencode(
                    {
                        "receptor": "0" + delivery.phone[3:],
                        "token": delivery.code,
                        "template": settings.KAVENEGAR_VERIFY_TEMPLATE,
                        "type": "sms",
                    }
                ),
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            )
            response = connection.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                raise ValueError
            payload = json.loads(raw)
            if payload["return"]["status"] != 200 or not payload.get("entries"):
                raise ValueError
        except Exception:
            # Provider exceptions can contain the key-bearing URL or OTP. Never propagate
            # them, log response bodies, follow redirects or retry an uncertain send.
            failed = True
        finally:
            if connection is not None:
                with contextlib.suppress(Exception):
                    connection.close()
        if failed:
            raise OtpDeliveryUnavailable("OTP delivery is unavailable.") from None
