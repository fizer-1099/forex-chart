@echo off
REM یادآوری: هر تنظیم در این فایل باید با کلمه‌ی set شروع شود (مثل set STREAM_ALLOW_TOKEN=0)؛ بدون set ویندوز خطای «is not recognized» می‌دهد.
REM قبل از اجرا این مقادیر را عوض کنید
set BRIDGE_TOKEN=PUT_A_LONG_RANDOM_TOKEN_HERE
REM پلتفرم: both (هر دو همزمان؛ انتخاب از داخل اپ) یا mt5 یا mt4
REM برای MT4 اکسپرت mt4\FxBridge.mq4 باید داخل MT4 اجرا شود؛ راهنما در README-VPS.md
set MT_PLATFORM=both
REM اختلاف ساعت سرور بروکر با UTC (ساعت). اگر بروکر شما ساعت تابستانی/زمستانی دارد (مثلاً GMT+2 زمستان و GMT+3 تابستان)
REM باید با هر تغییر ساعت اصلاحش کنید؛ اشتباه بودنش کندل‌ها را یک ساعت جابه‌جا نشان می‌دهد. برای MT5 می‌توانید خالی بگذارید تا خودکار تشخیص داده شود.
set MT5_UTC_OFFSET=3
set MAX_LOT=0.1
REM پورت اکسپرت MT4 (فقط داخل خود VPS). MT4 فقط پورت 80 یا 443 را قبول می‌کند
set EA_PORT=80
REM بعد از به‌روزرسانی اپ به نسخه 49 این را 0 کنید تا توکن اصلی هیچ‌وقت داخل URL قرار نگیرد (اپ از کلید فقط‌خواندنی استفاده می‌کند)
set STREAM_ALLOW_TOKEN=1
REM تحلیل هوشمند: ترجیحاً از داخل اپ (تحلیل هوشمند ← تنظیم سرویس) تنظیم کنید؛ اینجا فقط مقدار پیش‌فرض است
set ANTHROPIC_API_KEY=
set AI_MODEL=claude-sonnet-5-5
REM ربات تلگرام (اختیاری): توکن از @BotFather و شناسه چت (برنامه با «یافتن Chat ID» نشانتان می‌دهد)
set TELEGRAM_BOT_TOKEN=
set TELEGRAM_CHAT_ID=
REM اگر تست تلگرام خطای CERTIFICATE_VERIFY_FAILED داد، این خط را از حالت کامنت دربیاورید (0 = بدون بررسی گواهی، فقط برای تلگرام)
REM set TELEGRAM_VERIFY_SSL=0
python mt5_bridge.py
pause
