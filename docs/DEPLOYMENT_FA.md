# راهنمای انتشار

Frontend: React / TypeScript / TanStack / Vite / Nitro SSR. تنظیمات عمومی Build:

    npm ci
    export VITE_DATA_ADAPTER=api
    export VITE_API_BASE_URL=https://tournomatch.ir
    ./node_modules/.bin/tsc --noEmit
    ./node_modules/.bin/vitest run
    NODE_ENV=production npm run build

Backend: Django / PostgreSQL / Redis / Celery. ابتدا manage.py check و بررسی migrationها، سپس Canary. پیش از تغییر دیتابیس backup خصوصی ضروری است.

سرویس‌ها: turnoment-frontend، turnoment-backend، turnoment-events.service، turnoment-achievements.timer، turnoment-honors.timer، turnoment-seasons.timer.

انتشار: Release مستقل، تست، Canary، بررسی SSR/API/Assets، فعال‌سازی، بررسی Production و Rollback در شکست.

تنظیمات عملیاتی واقعی systemd/nginx، env، دیتابیس و دارایی‌های بیرون سورس جزو این Snapshot عمومی نیستند و برای بازیابی کامل به backup خصوصی و قالب تنظیمات پاک‌سازی‌شده نیاز دارند.
