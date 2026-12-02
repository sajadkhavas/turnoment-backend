from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


APP_LABELS = {
    "accounts": "حساب‌ها و بازیکنان",
    "achievements": "دستاوردها",
    "audit": "سوابق عملیات",
    "auth": "گروه‌ها و مجوزها",
    "brackets": "جدول مسابقات",
    "challenges": "چالش‌ها",
    "checkins": "حضور بازیکنان",
    "disputes": "اعتراض‌ها",
    "games": "بازی‌ها",
    "gaming_centers": "گیم‌نت‌ها",
    "gaming_resources": "تصاویر و امکانات",
    "matches": "دیدارها",
    "moderation": "نظارت",
    "notifications": "اعلان‌ها",
    "rankings": "رتبه‌بندی",
    "registrations": "ثبت‌نام‌ها",
    "results": "نتایج",
    "rulesets": "قوانین بازی",
    "teams": "تیم‌ها",
    "tournaments": "مسابقات و امور مالی",
}

MODEL_LABELS = {
    "accounts.user": "کاربران",
    "accounts.playerprofile": "پروفایل بازیکنان",
    "accounts.otpchallenge": "کدهای ورود",
    "accounts.otprequeststate": "وضعیت درخواست کد ورود",
    "achievements.achievementcategory": "دسته‌بندی دستاوردها",
    "achievements.achievementdefinition": "تعریف دستاوردها",
    "achievements.achievementprogress": "پیشرفت دستاوردها",
    "achievements.achievementprogressevent": "رویدادهای دستاورد",
    "auth.group": "گروه‌های دسترسی",
    "audit.auditrecord": "سوابق عملیات",
    "audit.domainevent": "رویدادهای سامانه",
    "brackets.bracketmatch": "دیدارهای جدول",
    "brackets.bracketround": "دورهای مسابقه",
    "checkins.checkin": "حضورها",
    "disputes.dispute": "اعتراض‌ها",
    "games.game": "بازی‌ها",
    "gaming_centers.centermembership": "اعضای گیم‌نت",
    "gaming_centers.city": "شهرها",
    "gaming_centers.hostratebucket": "محدودیت درخواست میزبانی",
    "gaming_centers.gamingcenter": "گیم‌نت‌ها",
    "gaming_centers.hostapplication": "درخواست‌های میزبانی",
    "gaming_resources.equipment": "تجهیزات",
    "gaming_resources.galleryimage": "گالری مرکز",
    "gaming_resources.openinghour": "ساعت‌های کاری",
    "gaming_resources.station": "ایستگاه‌های بازی",
    "gaming_resources.photosubmission": "بررسی تصاویر",
    "matches.match": "دیدارها",
    "moderation.moderationcase": "پرونده‌های نظارت",
    "moderation.moderationdecision": "تصمیم‌های نظارت",
    "notifications.notification": "اعلان‌ها",
    "notifications.notificationdelivery": "ارسال اعلان‌ها",
    "rankings.season": "فصل‌ها",
    "registrations.registration": "ثبت‌نام‌ها",
    "results.matchresult": "نتایج دیدارها",
    "results.finalizedresultevent": "رویدادهای نتیجهٔ نهایی",
    "rulesets.ruleset": "قوانین بازی",
    "teams.team": "تیم‌ها",
    "teams.teaminvite": "دعوت‌نامه‌های تیم",
    "teams.teammembership": "عضویت‌های تیم",
    "tournaments.tournament": "مسابقات",
    "tournaments.financereceipt": "رسیدهای مالی",
    "tournaments.organizerpaymentsettings": "تنظیمات پرداخت میزبان",
}


def is_platform_operator(user):
    # Being center staff, or merely having is_staff=True, must never confer
    # platform-wide privileges. P01 superusers are the conservative initial authority.
    return bool(
        user.is_authenticated and user.is_active and user.is_staff and user.is_superuser
    )


class PlatformAdminSite(AdminSite):
    site_header = "مدیریت تورنو مچ"
    site_title = "تورنو مچ"
    index_title = "مدیریت مسابقات و مراکز"

    def get_app_list(self, request, app_label=None):
        apps = super().get_app_list(request, app_label)
        for app in apps:
            app["name"] = APP_LABELS.get(app["app_label"], app["name"])
            for model in app["models"]:
                label = model["model"]._meta.label_lower
                model["name"] = MODEL_LABELS.get(label, model["name"])
            app["models"].sort(key=lambda model: model["name"])
        return sorted(apps, key=lambda app: app["name"])

    def has_permission(self, request):
        return is_platform_operator(request.user)


class PlatformAdminConfig(AdminConfig):
    default_site = "apps.moderation.admin_site.PlatformAdminSite"
